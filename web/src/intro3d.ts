/**
 * Loading screen that is itself 3D: a blueprint outline of the gasifier fills up with the download progress,
 * then the real (baked) device builds up through it, and the screen fades into the page.
 * The download is the same one the 3D viewer uses (gasifier-asset), so the viewer is ready right after.
 * Shown once per browser tab (sessionStorage "intro3d") and never to a signed-in user; the <head> of each page hides
 * the body until it starts.
 */
import * as THREE from "three";
import { loadGasifier } from "./gasifier-asset";

const CSS = `
.intro3d{position:fixed;inset:0;z-index:9999;visibility:visible;background:radial-gradient(ellipse at 50% 38%,#f8f7ee 0%,#F0EFE0 58%,#e7e5d2 100%);transition:opacity .7s ease}
.intro3d.out{opacity:0;pointer-events:none}
.intro3d canvas{position:absolute;inset:0;width:100%;height:100%;display:block}
.i3-ui{position:absolute;left:0;right:0;bottom:8vh;display:flex;flex-direction:column;align-items:center;gap:10px;color:#17283a;direction:rtl}
.i3-brand{display:flex;align-items:center;gap:12px;font-size:26px;font-weight:500}
.i3-msg{font-size:15px;color:#586577}
.i3-bar{width:min(320px,70vw);height:4px;border-radius:4px;background:#d9d7c4;overflow:hidden}
.i3-bar i{display:block;height:100%;width:100%;background:#4688BD;border-radius:inherit;transform-origin:right;transform:scaleX(0)}
.i3-pct{font-size:13px;color:#586577;font-variant-numeric:tabular-nums}
.i3-skip{position:absolute;top:18px;left:18px;background:transparent;border:1px solid #d9d7c4;color:#586577;border-radius:999px;padding:6px 16px;font:inherit;font-size:13px;cursor:pointer}
.i3-skip:hover{border-color:#4688BD;color:#2f6c9e}
`;

// outline of the device in three.js coordinates, from the parts' bounding boxes in gasifier.glb
type Box = { box: [number, number, number, number, number, number] };
type Cyl = { cyl: [number, number, number, number, number] }; // x, z, r, y0, y1
const OUTLINE: (Box | Cyl)[] = [
  { cyl: [0, 0, 0.38, 0, 1.95] },                     // reactor
  { box: [0.3, 0.03, -0.27, 1.3, 0.72, 0.27] },        // side box
  { box: [1.3, 0.06, -0.4, 2.3, 1.26, 0.4] },          // cooling & washing box
  { box: [2.51, 0.1, -0.38, 3.45, 1.4, 0.38] },        // filter box
  { cyl: [3.88, 0, 0.21, 0.08, 1.06] },                // fine filter
  { box: [4.45, 0, -0.4, 5.65, 1.28, 0.41] },          // genset
];
const FILL_TOP = 2.0;     // height the outline fills to (reactor top 1.95)
const BUILD_TOP = 2.8;    // height the real model reveals to (open lid ~2.7)

function outlineGeometry(): THREE.BufferGeometry {
  const p: number[] = [];
  const seg = (a: number[], b: number[]) => p.push(...a, ...b);
  for (const s of OUTLINE) {
    if ("box" in s) {
      const [x0, y0, z0, x1, y1, z1] = s.box;
      const c = [[x0, z0], [x1, z0], [x1, z1], [x0, z1]];
      for (let i = 0; i < 4; i++) {
        const [ax, az] = c[i], [bx, bz] = c[(i + 1) % 4];
        seg([ax, y0, az], [bx, y0, bz]); seg([ax, y1, az], [bx, y1, bz]); seg([ax, y0, az], [ax, y1, az]);
      }
    } else {
      const [x, z, r, y0, y1] = s.cyl, n = 40;
      for (let i = 0; i < n; i++) {
        const a = (i / n) * Math.PI * 2, b = ((i + 1) / n) * Math.PI * 2;
        for (const y of [y0, y1]) seg([x + r * Math.cos(a), y, z + r * Math.sin(a)], [x + r * Math.cos(b), y, z + r * Math.sin(b)]);
        if (i % 5 === 0) seg([x + r * Math.cos(a), y0, z + r * Math.sin(a)], [x + r * Math.cos(a), y1, z + r * Math.sin(a)]);
      }
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3));
  return g;
}

const ease = (t: number) => 1 - Math.pow(1 - Math.min(Math.max(t, 0), 1), 3);
const toAr = (n: number) => String(n); // i18n.ts shows it in the page language's digits

/** A canvas showing the blueprint outline (fills with `progress`) and the real device building up through it (`build`). */
export interface Stage {
  progress: number;  // 0..1 outline fill
  build: number;     // 0..1 how far the real device has risen through the outline (shown once the model is loaded)
  hasModel(): boolean;
  failed(): boolean;
  dispose(): void;
}

export function createStage(canvas: HTMLCanvasElement): Stage {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.toneMapping = THREE.AgXToneMapping;
  renderer.toneMappingExposure = 0.9;
  renderer.localClippingEnabled = true;
  const scene = new THREE.Scene();
  scene.add(new THREE.HemisphereLight("#fffaf0", "#8a8780", 1.2));
  const sun = new THREE.DirectionalLight("#ffffff", 1.4);
  sun.position.set(4, 8, 6);
  scene.add(sun);
  const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 100);
  const target = new THREE.Vector3(2.95, 0.8, 0);

  // keep y <= constant
  const fillPlane = new THREE.Plane(new THREE.Vector3(0, -1, 0), 0);
  const buildPlane = new THREE.Plane(new THREE.Vector3(0, -1, 0), -0.05);
  const lineGeo = outlineGeometry();
  const dimMat = new THREE.LineBasicMaterial({ color: "#4688BD", transparent: true, opacity: 0.22, toneMapped: false });
  const fullMat = new THREE.LineBasicMaterial({ color: "#2f6c9e", transparent: true, opacity: 1, toneMapped: false, clippingPlanes: [fillPlane] });
  scene.add(new THREE.LineSegments(lineGeo, dimMat), new THREE.LineSegments(lineGeo, fullMat));

  let model = false, failed = false, disposed = false;
  const ownMats: THREE.Material[] = [];
  loadGasifier().then((gltf) => {
    if (disposed) return;
    const root = gltf.scene.clone(true); // shares geometry/textures with the viewer; materials below are our own
    root.traverse((o) => {
      const m = o as THREE.Mesh;
      if (!m.isMesh) return;
      if (m.name.startsWith("lab_")) { m.visible = false; return; }
      const src = m.material as THREE.MeshStandardMaterial;
      const mat = src.name.startsWith("baked_") && src.map
        ? new THREE.MeshBasicMaterial({ map: src.map, toneMapped: false })
        : src.clone();
      mat.clippingPlanes = [buildPlane];
      ownMats.push(mat);
      m.material = mat;
    });
    scene.add(root);
    model = true;
  }).catch(() => { failed = true; });

  const stage: Stage = {
    progress: 0, build: 0,
    hasModel: () => model,
    failed: () => failed,
    dispose() {
      if (disposed) return;
      disposed = true;
      cancelAnimationFrame(raf);
      lineGeo.dispose(); dimMat.dispose(); fullMat.dispose(); ownMats.forEach((m) => m.dispose());
      renderer.dispose();
      renderer.forceContextLoss();
    },
  };

  let last = performance.now(), t = 0, raf = 0, w = 0, h = 0;
  function frame(now: number) {
    const dt = Math.min((now - last) / 1000, 0.05);
    last = now; t += dt;
    if (canvas.clientWidth !== w || canvas.clientHeight !== h) {
      w = canvas.clientWidth; h = canvas.clientHeight;
      if (w && h) { renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); }
    }
    fillPlane.constant = 0.02 + stage.progress * FILL_TOP;
    const b = model ? ease(stage.build) : 0;
    buildPlane.constant = -0.05 + b * (BUILD_TOP + 0.05);
    fullMat.opacity = 1 - b * 0.85;
    dimMat.opacity = 0.22 * (1 - b);

    // camera: slow sway in front of the device, distance fitted to the canvas
    const fovT = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    const d = Math.max(1.8 / fovT, 4.0 / (fovT * camera.aspect)) * 1.08;
    const a = Math.sin(t * 0.35) * 0.22 + 0.2;
    camera.position.set(target.x + Math.sin(a) * d, target.y + d * 0.3, target.z + Math.cos(a) * d);
    camera.lookAt(target);
    if (w && h) renderer.render(scene, camera);
    raf = requestAnimationFrame(frame);
  }
  raf = requestAnimationFrame(frame);
  return stage;
}

export async function playIntro(): Promise<void> {
  const html = document.documentElement;
  const reveal = () => { html.classList.remove("i3-pending"); try { sessionStorage.setItem("intro3d", "1"); } catch { /* private mode */ } };

  const style = document.createElement("style");
  style.textContent = CSS;
  document.head.append(style);
  const el = document.createElement("div");
  el.className = "intro3d";
  el.innerHTML = `<canvas></canvas>
    <div class="i3-ui">
      <div class="i3-brand"><img src="/favicon.svg" alt="" width="38" height="38" /><span>مُفكِّك</span></div>
      <div class="i3-msg">جاري تجهيز الجهاز…</div>
      <div class="i3-bar"><i></i></div>
      <div class="i3-pct">0٪</div>
    </div>
    <button type="button" class="i3-skip">تخطّي</button>`;
  document.body.append(el);
  const msg = el.querySelector<HTMLElement>(".i3-msg")!, bar = el.querySelector<HTMLElement>(".i3-bar i")!, pct = el.querySelector<HTMLElement>(".i3-pct")!;
  const stage = createStage(el.querySelector("canvas")!);
  let bytes = 0;
  loadGasifier((f) => (bytes = f)).catch(() => {});

  let phase: "load" | "build" | "hold" | "out" = "load", phaseT = 0, last = performance.now(), shown = 0, raf = 0;
  let finish!: () => void;
  const finished = new Promise<void>((r) => (finish = r));

  function fadeOut() {
    if (phase === "out") return;
    phase = "out";
    reveal();
    el.classList.add("out");
    setTimeout(() => { cancelAnimationFrame(raf); stage.dispose(); el.remove(); finish(); }, 750);
  }
  el.querySelector(".i3-skip")!.addEventListener("click", fadeOut);

  function frame(now: number) {
    const dt = Math.min((now - last) / 1000, 0.05);
    last = now; phaseT += dt;
    if (stage.failed() && phase === "load") fadeOut();
    // displayed progress: bytes fill to 90%, decoding the last 10%
    const model = stage.hasModel();
    const goal = model ? 1 : bytes * 0.9;
    shown += (goal - shown) * (1 - Math.exp(-dt * (model ? 6 : 3)));
    if (phase === "load" && model && shown > 0.985) { phase = "build"; phaseT = 0; msg.textContent = "الجهاز جاهز"; }
    if (phase === "build" && phaseT > 1.4) { phase = "hold"; phaseT = 0; }
    if (phase === "hold" && phaseT > 0.7) fadeOut();
    bar.style.transform = `scaleX(${shown})`;
    pct.textContent = `${toAr(Math.round(shown * 100))}٪`;
    stage.progress = shown;
    stage.build = phase === "load" ? 0 : phase === "build" ? phaseT / 1.4 : 1;
    if (phase !== "out") raf = requestAnimationFrame(frame);
  }
  raf = requestAnimationFrame(frame);
  return finished;
}
