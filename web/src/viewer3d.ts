/**
 * 3D gasifier walkthrough for the demo. The machine geometry is built with Sculta (model3d/gasifier.sculta ->
 * public/models/gasifier.glb); this file only animates it with three.js: feed, air, the gas made of the species the
 * model predicted (in its predicted proportions), dust, ash, the engine and the energy on the screen.
 * The machine is illustrative (a small downdraft unit); its dimensions are not those of a real product.
 */
import { tr, isEn, localDigits } from "./i18n";
import * as THREE from "three";
import { loadGasifier } from "./gasifier-asset";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

export interface GasSnapshot {
  feedAr: string; reactorAr: string; goalAr: string;
  T_C: number; ER: number; SBR: number;
  /** likely dry, N2-free vol % from the model */
  vol: { H2: number; CO: number; CO2: number; CH4: number };
  kwhPerKg: { low: number; likely: number; high: number };
  kwhTotal: { low: number; likely: number; high: number };
  nm3Total: { low: number; likely: number; high: number };
  kg: number; dryKg: number;
}

type V3 = [number, number, number];
/** Sculta is Z-up (x, y, z); glTF / three.js is Y-up: (x, z, -y) */
const v = ([x, y, z]: V3) => new THREE.Vector3(x, z, -y);

/* ---------- polyline helper with arc-length parameter ---------- */
class Path {
  pts: THREE.Vector3[]; cum: number[]; len: number;
  constructor(points: V3[] | THREE.Vector3[]) {
    this.pts = points.map((p) => (p instanceof THREE.Vector3 ? p : v(p)));
    this.cum = [0];
    for (let i = 1; i < this.pts.length; i++) this.cum.push(this.cum[i - 1] + this.pts[i].distanceTo(this.pts[i - 1]));
    this.len = this.cum[this.cum.length - 1];
  }
  at(u: number, out: THREE.Vector3) {
    const d = THREE.MathUtils.clamp(u, 0, 1) * this.len;
    let i = 1;
    while (i < this.cum.length - 1 && this.cum[i] < d) i++;
    const seg = this.cum[i] - this.cum[i - 1] || 1;
    return out.lerpVectors(this.pts[i - 1], this.pts[i], (d - this.cum[i - 1]) / seg);
  }
}
const helix = (cx: number, cy: number, r: number, z0: number, z1: number, turns: number, a0 = 0, n = 60): V3[] =>
  Array.from({ length: n + 1 }, (_, i) => {
    const t = i / n, a = a0 + t * turns * Math.PI * 2;
    return [cx + r * Math.cos(a), cy + r * Math.sin(a), z0 + (z1 - z0) * t] as V3;
  });

/* ---------- flows (Sculta coordinates, from gasifier.sculta) ---------- */
// reactor axis at (0,0); the front-left quarter (x<0, y<0) is cut open. Zones: drying 1.45–1.9, pyrolysis 1.05–1.45,
// oxidation (throat) 0.75–1.05, reduction 0.4–0.75, grate 0.35.
const FEED = new Path([[0, 0, 2.6], [0, 0, 1.92]]);
const AIR = new Path([[-0.68, 0.12, 0.9], [-0.38, 0.12, 0.9], [-0.18, 0.02, 0.9], [-0.13, -0.13, 0.88]]);
const GAS = new Path([
  [-0.14, -0.14, 0.7], [-0.12, -0.12, 0.3], [0.1, 0, 0.22], [0.45, 0, 0.25], [0.6, 0, 0.3], [0.6, 0, 0.62],
  [1.3, 0, 0.62], [1.45, 0, 0.62], [1.5, 0, 1.05], [1.65, 0, 0.35], [1.8, 0, 1.05], [1.95, 0, 0.35], [2.1, 0, 1.0], [2.25, 0, 0.6],
  [2.55, 0, 0.6], [2.65, 0, 1.2], [2.95, 0, 1.25], [3.12, -0.22, 0.85], [3.3, 0, 1.2], [3.45, 0, 1.25],
  [3.55, 0, 1.25], [3.55, 0, 0.4], [3.7, 0, 0.4], [3.88, 0, 0.3], [3.88, 0, 1.06], [3.88, 0, 1.28], [4.3, 0, 1.28], [4.48, 0, 0.8], [4.8, 0, 0.55],
]);
const POWER = new Path([[5.6, 0.25, 0.3], [6.1, 0.25, 0.3], [6.1, 0.25, 0.12], [6.25, 0.25, 0.3], [6.25, 0.25, 1.12]]);

const SPECIES = [
  { k: "H2", ar: "هيدروجين H₂", color: new THREE.Color("#7fd3ff") },
  { k: "CO", ar: "أول أكسيد الكربون CO", color: new THREE.Color("#ffb347") },
  { k: "CO2", ar: "ثاني أكسيد الكربون CO₂", color: new THREE.Color("#9aa3ab") },
  { k: "CH4", ar: "ميثان CH₄", color: new THREE.Color("#7ee08a") },
] as const;

/* ---------- labels and tour ---------- */
const LABELS: { key: string; ar: string; at: V3 }[] = [
  { key: "reactor", ar: "المغوّز (المفاعل)", at: [0, 0, 2.25] },
  { key: "air", ar: "دخول الهواء", at: [-0.78, 0.12, 1.05] },
  { key: "ash", ar: "مخرج الفحم والرماد", at: [-0.72, 0, 0.4] },
  { key: "washer", ar: "تبريد وغسل الغاز", at: [1.8, 0, 1.5] },
  { key: "fan", ar: "مروحة سحب الغاز", at: [1.95, -0.5, 1.2] },
  { key: "filter", ar: "الفلتر", at: [2.98, 0, 1.62] },
  { key: "pump", ar: "مضخة الغاز", at: [3.15, -0.45, 1.12] },
  { key: "fine", ar: "فلتر دقيق", at: [3.88, 0, 1.48] },
  { key: "genset", ar: "محرك غاز + مولّد", at: [5.05, 0, 1.2] },
  { key: "lamp", ar: "الكهرباء", at: [6.25, 0.25, 1.48] },
];
const ZONE_LABELS: { key: string; ar: string; at: V3 }[] = [
  { key: "z-dry", ar: "تجفيف", at: [-0.24, -0.42, 1.68] },
  { key: "z-pyro", ar: "انحلال حراري", at: [-0.24, -0.42, 1.25] },
  { key: "z-ox", ar: "أكسدة (حرق جزئي)", at: [-0.24, -0.42, 0.9] },
  { key: "z-red", ar: "اختزال ← يتكوّن الغاز", at: [-0.24, -0.42, 0.57] },
];

interface Step { title: string; body: (s: GasSnapshot | null) => string; cam: V3; target: V3; focus: string[]; /** width (m) that must fit on screen */ span: number }
const f1 = (x: number, d = 1) => x.toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d });
const f0 = (x: number) => Math.round(x).toLocaleString("en-US");
const STEPS: Step[] = [
  {
    title: "الجهاز كامل", cam: [2.6, -6.8, 3.0], target: [2.65, 0, 0.7], focus: [], span: 8.4,
    body: (s) => `وحدة تغويز صغيرة تحوّل المخلفات الزراعية إلى غاز وقود يشغّل محرك غاز ومولّد كهرباء. ${s ? `المادة الآن: <b>${s.feedAr}</b>، والكمية <b>${f0(s.kg)} كغ</b>.` : ""}`,
  },
  {
    title: "1. تعبئة المادة", cam: [-1.3, -2.6, 2.7], target: [0, 0, 1.5], focus: ["reactor"], span: 1.8,
    body: (s) => `${s ? `<b>${s.feedAr}</b> تُعبّأ` : "المادة تُعبّأ"} من فتحة أعلى المغوّز، وتنزل بوزنها ببطء عبر مناطقه.`,
  },
  {
    title: "2. التجفيف والانحلال الحراري", cam: [-1.4, -2.4, 1.9], target: [0, 0, 1.4], focus: ["z-dry", "z-pyro"], span: 1.4,
    body: () => `في الأعلى يتبخر ماء المادة، ثم تتفكك بالحرارة (بدون هواء) إلى أبخرة وقطران وفحم.`,
  },
  {
    title: "3. الأكسدة: حرق جزئي", cam: [-1.6, -2.3, 1.4], target: [-0.15, 0, 0.9], focus: ["air", "z-ox", "fan"], span: 1.7,
    body: (s) => `مروحة السحب (الخضراء) تسحب الغاز عبر الجهاز كله، فيدخل الهواء من فتحة جانب المغوّز بكمية <b>أقل بكثير</b> من اللازم للحرق الكامل. ${s ? `الموديل اختار <b>ER = ${f1(s.ER, 3)}</b>، يعني الهواء ≈ <bdi>${f0(s.ER * 100)}٪</bdi> من هواء الحرق الكامل.` : ""} هذا الحرق الجزئي يولّد الحرارة التي تشغّل باقي المراحل.`,
  },
  {
    title: "4. الاختزال: هنا يتكوّن الغاز", cam: [-1.4, -2.3, 1.0], target: [0, 0, 0.55], focus: ["z-red", "ash"], span: 1.5,
    body: (s) => `الفحم الساخن يتفاعل مع CO₂ وبخار الماء:<span class="eq" dir="ltr" translate="no">C + CO₂ → 2 CO</span><span class="eq" dir="ltr" translate="no">C + H₂O → CO + H₂</span>
      ${s ? `الغاز حسب الموديل: H₂ <b>${f1(s.vol.H2)}٪</b> · CO <b>${f1(s.vol.CO)}٪</b> · CO₂ <b>${f1(s.vol.CO2)}٪</b> · CH₄ <b>${f1(s.vol.CH4)}٪</b> (القيم المرجّحة، غاز جاف بدون N₂). ألوان الجزيئات في الأنابيب بنفس هذه النسب.` : ""}
      ما يتبقى من فحم ورماد يخرج من الفتحة السفلية.`,
  },
  {
    title: "5. تبريد وتنظيف الغاز", cam: [2.6, -4.0, 2.0], target: [2.6, 0, 0.75], focus: ["washer", "fan", "filter", "pump", "fine"], span: 3.6,
    body: () => `الغاز الحار يمر على صندوق التبريد والغسل فيتكثف الماء والقطران، ثم صندوق الفلتر ومضخة الغاز، ثم فلتر دقيق قبل المحرك.`,
  },
  {
    title: "6. محرك الغاز والمولّد", cam: [4.7, -4.4, 2.1], target: [5.45, 0, 0.7], focus: ["genset", "lamp"], span: 2.9,
    body: (s) => s
      ? `الغاز النظيف يحترق في محرك الغاز فيدير المولّد. طاقة الغاز لكميتك (منخفض – مرجّح – مرتفع): <bdi dir="ltr"><b>${f0(s.kwhTotal.low)} – ${f0(s.kwhTotal.likely)} – ${f0(s.kwhTotal.high)} kWh</b></bdi>. هذه طاقة كيميائية؛ الكهرباء الفعلية = هذه × كفاءة المحرك والمولّد في جهازك.`
      : `الغاز النظيف يحترق في محرك الغاز فيدير المولّد.`,
  },
  {
    title: "7. دور الذكاء الاصطناعي", cam: [2.6, -6.8, 3.0], target: [2.65, 0, 0.7], focus: ["reactor", "air", "genset"], span: 8.4,
    body: (s) => s
      ? `الموديل جرّب مئات الإعدادات لـ «${s.goalAr}» واختار: الحرارة <b>${f0(s.T_C)}°C</b>، ER <b>${f1(s.ER, 3)}</b>، ${s.SBR ? `بخار <b>${f1(s.SBR, 2)} كغ/كغ</b>` : "<b>بدون بخار</b>"}. كل هذا يعمل داخل المتصفح بدون إنترنت.`
      : `شغّل الموديل في «جرّب بنفسك» وارجع هنا لترى إعداداته وأرقامه على الجهاز.`,
  },
];

export interface Viewer { setData(s: GasSnapshot | null): void; goStep(i: number): void; toggleTour(): boolean; resize(): void }

export async function mountViewer(host: HTMLElement, ui: { caption: HTMLElement; steps: HTMLElement; legend: HTMLElement; labels: HTMLElement }): Promise<Viewer> {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  // most surfaces carry baked Cycles lighting (shown unlit); tone mapping only affects the few live materials
  renderer.toneMapping = THREE.AgXToneMapping;
  renderer.toneMappingExposure = 0.9;
  host.prepend(renderer.domElement);

  const scene = new THREE.Scene();
  scene.background = new THREE.Color("#cfcbc2");
  scene.fog = new THREE.Fog("#cfcbc2", 16, 40);
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;

  const camera = new THREE.PerspectiveCamera(38, 1, 0.05, 100);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.maxPolarAngle = Math.PI * 0.49;
  controls.minDistance = 1.5;
  controls.maxDistance = 24;

  scene.add(new THREE.HemisphereLight("#fffaf0", "#8a8780", 1.2));
  const sun = new THREE.DirectionalLight("#ffffff", 1.4);
  sun.position.copy(v([3, -5, 9]));
  sun.target.position.copy(v([2.8, 0, 0]));
  scene.add(sun, sun.target);
  const glow = new THREE.PointLight("#ff7a1a", 0, 3, 1.6);
  glow.position.copy(v([-0.15, -0.15, 0.9]));
  scene.add(glow);
  const bulb = new THREE.PointLight("#ffd27a", 1.6, 2.5, 1.6);
  bulb.position.copy(v([6.25, 0.25, 1.2]));
  scene.add(bulb);

  /* ---- machine ---- */
  const gltf = await loadGasifier(); // shared with the intro screen: one download per page
  const parts = new Map<string, THREE.Mesh>();
  gltf.scene.traverse((o) => {
    if (!(o as THREE.Mesh).isMesh) return;
    const m = o as THREE.Mesh;
    const src = m.material as THREE.MeshStandardMaterial;
    // baked parts: show the Cycles bake exactly (colour, light, shadow, grime), no real-time shading on top
    m.material = src.name.startsWith("baked_") && src.map
      ? new THREE.MeshBasicMaterial({ map: src.map, toneMapped: false, name: src.name })
      : src.clone();
    const name = (m.name || m.parent?.name || "").replace(/_\d+$/, "");
    parts.set(name, m);
  });
  scene.add(gltf.scene);
  // pieces of lab_props that sit on a wall (floor cove, wall box, conduit) are split off so they hide with that wall
  const splitOff = (src: THREE.Mesh | undefined, keep: (x: number, y: number, z: number) => boolean) => {
    if (!src) return undefined;
    const g = src.geometry, pos = g.attributes.position, idx = g.index;
    const n = idx ? idx.count : pos.count, a: number[] = [], b: number[] = [];
    const p = new THREE.Vector3();
    for (let i = 0; i < n; i += 3) {
      let all = true;
      for (let k = 0; k < 3; k++) { const vi = idx ? idx.getX(i + k) : i + k; p.fromBufferAttribute(pos, vi).applyMatrix4(src.matrixWorld); if (!keep(p.x, p.y, p.z)) { all = false; break; } }
      for (let k = 0; k < 3; k++) (all ? b : a).push(idx ? idx.getX(i + k) : i + k);
    }
    if (!b.length) return undefined;
    const g2 = g.clone(); g2.setIndex(b); g.setIndex(a);
    const m = new THREE.Mesh(g2, src.material); m.applyMatrix4(src.matrixWorld); scene.add(m);
    return m;
  };
  const props = parts.get("lab_props"); props?.updateWorldMatrix(true, false);
  const onBack = splitOff(props, (_x, _y, z) => z < -1.3), onLeft = splitOff(props, (x) => x < -1.7);
  const wb = parts.get("lab_wall_back"), wl = parts.get("lab_wall_left");
  const wallBack = { set visible(v: boolean) { if (wb) wb.visible = v; if (onBack) onBack.visible = v; } };
  const wallLeft = { set visible(v: boolean) { if (wl) wl.visible = v; if (onLeft) onLeft.visible = v; } };
  if (location.hostname === "localhost") Object.assign(window, { __v3d: { camera, controls, parts } });
  // shells that turn see-through in the gas-cleaning step, so the flow inside the boxes is visible
  const XRAY: Record<string, number> = { side_box: 0.35, pipe_ab: 0.35, washer: 0.28, washer_trough: 0.45, pipe_bc: 0.35, filter_box: 0.28,
    pipe_cd: 0.35, fine_filter: 0.45, fine_boxes: 0.55 };
  const xrayMats = Object.entries(XRAY).flatMap(([k, op]) => { const m = parts.get(k); return m ? [{ mat: m.material as THREE.Material, op }] : []; });
  let xray = 0, xrayGoal = 0;
  function applyXray() {
    for (const { mat, op } of xrayMats) {
      const on = xray > 0.01;
      if (mat.transparent !== on) { mat.transparent = on; mat.depthWrite = !on; mat.needsUpdate = true; }
      mat.opacity = 1 - xray * (1 - op);
    }
  }
  const hoseM = parts.get("hose")?.material as THREE.Material | undefined;
  if (hoseM) Object.assign(hoseM, { transparent: true, opacity: 0.55, depthWrite: false });
  const zoneMat = (k: string) => parts.get(k)?.material as THREE.MeshStandardMaterial | undefined;
  // spin the flywheel and generator around their own axis
  const spinners = ["flywheel"].map((k) => parts.get(k)).filter(Boolean).map((m) => {
    const g = m!.geometry; g.computeBoundingBox();
    const c = g.boundingBox!.getCenter(new THREE.Vector3());
    g.translate(-c.x, -c.y, -c.z); m!.position.add(c);
    return m!;
  });

  /* ---- control-panel screen (canvas texture) ---- */
  const scr = document.createElement("canvas"); scr.width = 512; scr.height = 330;
  const scrTex = new THREE.CanvasTexture(scr); scrTex.colorSpace = THREE.SRGBColorSpace;
  const screen = new THREE.Mesh(new THREE.PlaneGeometry(0.32, 0.21), new THREE.MeshBasicMaterial({ map: scrTex, toneMapped: false }));
  screen.position.copy(v([4.75, -0.398, 0.92]));
  scene.add(screen);
  let snap: GasSnapshot | null = null;
  function drawScreen() {
    const c = scr.getContext("2d")!;
    c.fillStyle = "#06281f"; c.fillRect(0, 0, 512, 330);
    c.fillStyle = "#7ef0c0"; c.textAlign = "center"; c.direction = isEn ? "ltr" : "rtl";
    c.font = "bold 34px -apple-system, Tahoma, sans-serif"; c.fillText(tr("طاقة الغاز"), 256, 62);
    c.font = "bold 92px -apple-system, Tahoma, sans-serif";
    c.fillText(snap ? localDigits(f0(snap.kwhTotal.likely)) : "—", 256, 175);
    c.font = "bold 36px -apple-system, Tahoma, sans-serif"; c.fillText("kWh", 256, 225);
    c.font = "26px -apple-system, Tahoma, sans-serif"; c.fillStyle = "#b9f5dc";
    c.fillText(snap ? localDigits(`${f0(snap.kwhTotal.low)} – ${f0(snap.kwhTotal.high)}  ·  ${f0(snap.kg)} kg`) : tr("شغّل الموديل"), 256, 290);
    scrTex.needsUpdate = true;
  }
  drawScreen();

  /* ---- particles ---- */
  const dummy = new THREE.Object3D();
  const tmp = new THREE.Vector3();
  const col = new THREE.Color();
  function swarm(n: number, r: number, mat: THREE.Material) {
    const im = new THREE.InstancedMesh(new THREE.SphereGeometry(r, 10, 8), mat, n);
    im.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    scene.add(im);
    return im;
  }
  const lit = () => new THREE.MeshStandardMaterial({ roughness: 0.6 });
  const glowMat = () => new THREE.MeshBasicMaterial({ toneMapped: false });

  const NF = 90, feed = swarm(NF, 0.035, lit());
  const feedSeed = Array.from({ length: NF }, (_, i) => ({ u: i / NF, a: Math.PI + 0.2 + Math.random() * (Math.PI / 2 - 0.4), r: 0.08 + Math.random() * 0.22, s: 0.7 + Math.random() * 0.6 }));
  const NA = 50, air = swarm(NA, 0.022, glowMat());
  for (let i = 0; i < NA; i++) air.setColorAt(i, col.set("#4da3ff"));
  const NG = 260, gas = swarm(NG, 0.028, glowMat());
  const gasSeed = Array.from({ length: NG }, (_, i) => ({ u: i / NG, j: new THREE.Vector3((Math.random() - 0.5) * 0.06, (Math.random() - 0.5) * 0.06, (Math.random() - 0.5) * 0.06), sp: 0 }));
  const ND = 24, dust = swarm(ND, 0.02, lit());
  for (let i = 0; i < ND; i++) dust.setColorAt(i, col.set("#8c8c8c"));
  const NW = 18, drops = swarm(NW, 0.022, glowMat());
  for (let i = 0; i < NW; i++) drops.setColorAt(i, col.set("#2f7fd6"));
  const NP = 14, power = swarm(NP, 0.03, glowMat());
  for (let i = 0; i < NP; i++) power.setColorAt(i, col.set("#ffe14d"));
  const NS = 22, smoke = swarm(NS, 0.08, new THREE.MeshStandardMaterial({ color: "#a9b1b6", transparent: true, opacity: 0.22, depthWrite: false }));

  /** gas species per particle, in the model's predicted (likely) proportions */
  function assignSpecies() {
    const w = snap ? SPECIES.map((s) => Math.max(0, snap!.vol[s.k])) : [1, 1, 1, 1];
    const tot = w.reduce((a, b) => a + b, 0) || 1;
    let acc = 0, idx = 0;
    const cuts = w.map((x) => (acc += x / tot));
    gasSeed.forEach((g, i) => {
      const q = (i + 0.5) / NG;
      idx = cuts.findIndex((c) => q <= c + 1e-9);
      g.sp = idx < 0 ? 3 : idx;
    });
    // shuffle so species are mixed along the pipe
    for (let i = NG - 1; i > 0; i--) { const k = Math.floor(Math.random() * (i + 1)); [gasSeed[i].sp, gasSeed[k].sp] = [gasSeed[k].sp, gasSeed[i].sp]; }
    gasSeed.forEach((g, i) => gas.setColorAt(i, SPECIES[g.sp].color));
    gas.instanceColor!.needsUpdate = true;
    ui.legend.innerHTML = SPECIES.map((s) => `<span><i style="background:#${s.color.getHexString()}"></i>${s.ar}${snap ? ` <b>${f1(snap.vol[s.k])}٪</b>` : ""}</span>`).join("");
  }
  assignSpecies();

  const ZONE_COLORS: [number, string][] = [[1.9, "#d2ad6b"], [1.45, "#8a5a2b"], [1.05, "#3b2414"], [0.9, "#ff8a1f"], [0.75, "#5a1d0a"], [0.4, "#2a2522"], [0.35, "#8f8f8f"]];
  const zoneColor = (z: number) => {
    for (let i = 1; i < ZONE_COLORS.length; i++) {
      const [z1, c1] = ZONE_COLORS[i], [z0, c0] = ZONE_COLORS[i - 1];
      if (z >= z1) return col.set(c0).lerp(new THREE.Color(c1), (z0 - z) / (z0 - z1));
    }
    return col.set("#8f8f8f");
  };

  /* ---- labels ---- */
  const allLabels = [...LABELS, ...ZONE_LABELS].map((l) => {
    const el = document.createElement("div");
    el.className = "lbl" + (l.key.startsWith("z-") ? " zone" : "");
    el.textContent = l.ar;
    ui.labels.appendChild(el);
    return { ...l, el, p: v(l.at) };
  });

  /** step camera, pulled back if the screen is too narrow to show the step's width */
  function fitCam(s: Step) {
    const tgt = v(s.target), dir = v(s.cam).sub(tgt);
    const hfov = 2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2) * camera.aspect);
    const need = (s.span / 2) / Math.tan(hfov / 2) * 1.08;
    return tgt.add(dir.setLength(Math.max(dir.length(), need)));
  }
  /* ---- tour ---- */
  let step = 0, tour = false, tourT = 0;
  const camGoal = new THREE.Vector3(), tgtGoal = new THREE.Vector3();
  let flying = false;
  ui.steps.innerHTML = STEPS.map((s, i) => `<button type="button" data-i="${i}">${i === 0 ? "الكل" : i}</button>`).join("");
  ui.steps.querySelectorAll<HTMLButtonElement>("button").forEach((b) => b.addEventListener("click", () => { tour = false; goStep(+b.dataset.i!); }));
  function goStep(i: number) {
    step = (i + STEPS.length) % STEPS.length;
    const s = STEPS[step];
    camGoal.copy(fitCam(s)); tgtGoal.copy(v(s.target)); flying = true;
    ui.caption.innerHTML = `<h3>${s.title}</h3><p>${s.body(snap)}</p>`;
    ui.steps.querySelectorAll("button").forEach((b, k) => b.classList.toggle("on", k === step));
    for (const l of allLabels) l.el.classList.toggle("focus", s.focus.includes(l.key));
    xrayGoal = s.focus.includes("washer") ? 1 : 0;
  }
  controls.addEventListener("start", () => { flying = false; tour = false; host.dispatchEvent(new Event("tourstop")); });
  goStep(0);

  const reactorC = v([0, 0, 1.1]);
  // labels hidden behind solid parts (checked a few times a second)
  const ray = new THREE.Raycaster();
  const hiddenBehind = new Set<string>();
  let occT = 0;
  function checkOcclusion() {
    hiddenBehind.clear();
    const solids = [...parts.values()].filter((m) => !(m.material as THREE.Material).transparent && !m.name.startsWith("lab_"));
    for (const l of allLabels) {
      const d = camera.position.distanceTo(l.p);
      ray.set(camera.position, tmp.copy(l.p).sub(camera.position).normalize());
      ray.far = d - 0.12;
      if (ray.intersectObjects(solids, false).length) hiddenBehind.add(l.key);
    }
  }
  /* ---- loop ---- */
  const clock = new THREE.Clock();
  let t = 0;
  function frame() {
    // preloaded in a hidden tab: keep the loop alive but skip the work until the 3D tab is shown
    if (!host.offsetParent) { clock.getDelta(); requestAnimationFrame(frame); return; }
    const dt = Math.min(clock.getDelta(), 0.05);
    t += dt;
    if (tour) { tourT += dt; if (tourT > 8) { tourT = 0; goStep(step + 1); } }
    if (flying) {
      camera.position.lerp(camGoal, 1 - Math.exp(-dt * 2.2));
      controls.target.lerp(tgtGoal, 1 - Math.exp(-dt * 2.2));
      if (camera.position.distanceTo(camGoal) < 0.01) flying = false;
    }
    controls.update();
    // lab walls hide when the camera is behind them (back wall at three z=-1.5, left wall at x=-1.9)
    if (wallBack) wallBack.visible = camera.position.z > -1.45;
    if (wallLeft) wallLeft.visible = camera.position.x > -1.85;
    if (Math.abs(xray - xrayGoal) > 0.001) { xray += (xrayGoal - xray) * (1 - Math.exp(-dt * 4)); if (Math.abs(xray - xrayGoal) < 0.01) xray = xrayGoal; applyXray(); }

    // feed: hopper -> auger -> down through the zones (cut-open quarter) -> ash
    feedSeed.forEach((p, i) => {
      p.u = (p.u + dt * 0.035) % 1;
      let scale = p.s;
      if (p.u < 0.2) {
        // dropped in from the top opening
        FEED.at(p.u / 0.2, tmp).add(v([p.r * Math.cos(p.a), p.r * Math.sin(p.a), 0]).setY(0));
        col.set("#c9a15e");
      } else {
        // down through the cut-open quarter: drying -> pyrolysis -> throat -> reduction -> grate -> ash
        const k = (p.u - 0.2) / 0.8;
        const z = k < 0.9 ? 1.88 - (1.88 - 0.42) * (k / 0.9) : 0.34 - ((k - 0.9) / 0.1) * 0.22;
        const r = z > 0.75 && z < 1.05 ? p.r * (0.62 + 0.38 * (z - 0.75) / 0.3) : z <= 0.75 && z > 0.4 ? p.r * (0.62 + 0.33 * (0.75 - z) / 0.35) : p.r;
        tmp.copy(v([r * Math.cos(p.a), r * Math.sin(p.a), z]));
        zoneColor(z);
        scale = p.s * (z > 1.05 ? 1 : z > 0.4 ? 0.55 + 0.45 * (z - 0.4) / 0.65 : 0.45);
      }
      dummy.position.copy(tmp); dummy.scale.setScalar(scale); dummy.rotation.set(i, i * 2, 0); dummy.updateMatrix();
      feed.setMatrixAt(i, dummy.matrix); feed.setColorAt(i, col);
    });
    feed.instanceMatrix.needsUpdate = true; feed.instanceColor!.needsUpdate = true;

    for (let i = 0; i < NA; i++) {
      AIR.at(((i / NA) + t * 0.16) % 1, tmp);
      dummy.position.copy(tmp); dummy.scale.setScalar(1); dummy.updateMatrix(); air.setMatrixAt(i, dummy.matrix);
    }
    air.instanceMatrix.needsUpdate = true;

    gasSeed.forEach((g, i) => {
      const u = (g.u + t * 0.045) % 1;
      GAS.at(u, tmp).add(g.j);
      dummy.position.copy(tmp); dummy.scale.setScalar(u > 0.93 ? (1 - u) / 0.07 : 1); dummy.updateMatrix(); gas.setMatrixAt(i, dummy.matrix);
    });
    gas.instanceMatrix.needsUpdate = true;

    // dust / tar caught in the filter box, falling to its tray
    for (let i = 0; i < ND; i++) { const k = ((i * 0.618) + t * 0.12) % 1; tmp.copy(v([2.7 + ((i * 0.37) % 1) * 0.55, -0.1 + ((i * 0.53) % 1) * 0.2, 1.15 - k * 0.95])); dummy.position.copy(tmp); dummy.scale.setScalar(1); dummy.updateMatrix(); dust.setMatrixAt(i, dummy.matrix); }
    dust.instanceMatrix.needsUpdate = true;
    // water / condensate raining down in the washing box
    for (let i = 0; i < NW; i++) { const k = ((i * 0.618) + t * 0.35) % 1; tmp.copy(v([1.4 + ((i * 0.41) % 1) * 0.8, 0.12 + ((i * 0.29) % 1) * 0.15, 1.1 - k * 0.9])); dummy.position.copy(tmp); dummy.scale.setScalar(1); dummy.updateMatrix(); drops.setMatrixAt(i, dummy.matrix); }
    drops.instanceMatrix.needsUpdate = true;
    for (let i = 0; i < NP; i++) { POWER.at(((i / NP) + t * 0.5) % 1, tmp); dummy.position.copy(tmp); dummy.scale.setScalar(0.8 + 0.4 * Math.sin(t * 12 + i)); dummy.updateMatrix(); power.setMatrixAt(i, dummy.matrix); }
    power.instanceMatrix.needsUpdate = true;
    for (let i = 0; i < NS; i++) {
      const k = ((i / NS) + t * 0.12) % 1;
      tmp.copy(v([5.4 + k * 0.4 + Math.sin(i * 3.1 + t) * 0.05 * k, 0.18 + Math.cos(i * 1.7) * 0.08 * k, 1.28 + k * 1.3]));
      dummy.position.copy(tmp); dummy.scale.setScalar(0.4 + k * 2.2); dummy.updateMatrix(); smoke.setMatrixAt(i, dummy.matrix);
    }
    smoke.instanceMatrix.needsUpdate = true;

    const flick = 0.5 + 0.5 * Math.sin(t * 7) * Math.sin(t * 3.3 + 1);
    const ox = zoneMat("zone_oxidation"); if (ox) ox.emissiveIntensity = 1.4 + 0.8 * flick;
    const red = zoneMat("zone_reduction"); if (red) red.emissiveIntensity = 0.8 + 0.4 * flick;
    glow.intensity = 2.5 + 1.5 * flick;
    const lampM = zoneMat("lamp"); if (lampM) lampM.emissiveIntensity = 2.2 + 0.4 * Math.sin(t * 2);
    bulb.intensity = 1.6 + 0.3 * Math.sin(t * 2);
    for (const s of spinners) s.rotation.x = t * 9;

    // labels
    const w = renderer.domElement.clientWidth, h = renderer.domElement.clientHeight;
    occT += dt; if (occT > 0.2) { occT = 0; checkOcclusion(); }
    const near = camera.position.distanceTo(reactorC) < 4.2;
    for (const l of allLabels) {
      if ((l.key.startsWith("z-") && !near) || hiddenBehind.has(l.key)) { l.el.style.display = "none"; continue; }
      tmp.copy(l.p).project(camera);
      const vis = tmp.z < 1 && Math.abs(tmp.x) < 1.05 && Math.abs(tmp.y) < 1.05;
      l.el.style.display = vis ? "" : "none";
      if (vis) l.el.style.transform = `translate(-50%, -100%) translate(${((tmp.x + 1) / 2) * w}px, ${((1 - tmp.y) / 2) * h}px)`;
    }
    renderer.render(scene, camera);
    requestAnimationFrame(frame);
  }

  function resize() {
    const w = host.clientWidth, h = host.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    renderer.domElement.style.width = w + "px"; renderer.domElement.style.height = h + "px";
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  new ResizeObserver(() => { resize(); camGoal.copy(fitCam(STEPS[step])); flying = true; }).observe(host);
  resize();
  camera.position.copy(fitCam(STEPS[0])); controls.target.copy(v(STEPS[0].target));
  frame();

  return {
    setData(s) { snap = s; drawScreen(); assignSpecies(); goStep(step); },
    goStep: (i) => { tour = false; goStep(i); },
    toggleTour() { tour = !tour; tourT = 0; if (tour) goStep(0); return tour; },
    resize,
  };
}
