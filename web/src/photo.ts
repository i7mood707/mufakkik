/**
 * Photo helper for the lab: what is this material, and roughly how much of it is there?
 *
 * 1. Type: the waste-type classifier (EfficientNet-B0, ml/train_classifier.py) runs in the browser with
 *    onnxruntime-web. Same preprocessing as training: shorter side 256, centre crop 224, ImageNet mean/std.
 *    The ONNX already applies temperature scaling and softmax, so its output is a calibrated probability.
 * 2. Quantity: reference-object method from lib/quantity.ts. The user marks a known length, the pile's width and
 *    its height; volume is a range (cone / paraboloid / half-ellipsoid) and mass = volume × bulk density, only
 *    where the bulk density has a cited source (lib/feedstock.ts). Otherwise no mass is given.
 * Nothing leaves the browser.
 */
import * as ort from "onnxruntime-web/wasm";
import { CATEGORIES, category, proxiesOf, bulkDensity, type FeedstockCategory, type Range } from "../lib/feedstock";
import { pileSize, pileMassKg, type PixelLine } from "../lib/quantity";
import { readNum, localDigits } from "./i18n";

interface ClassifierMeta {
  classes: string[];
  input: { name: string; resize_shorter_side: number; center_crop: number; mean: number[]; std: number[] };
  output: { name: string };
  confidence_threshold: number;
  test: { accuracy: number; accuracy_farm_piles: number; per_class_recall: Record<string, number>; per_class_support: Record<string, number> };
}

const LABEL_AR: Record<string, string> = {
  battery: "بطاريات", biological: "مخلفات طعام وعضوية", cardboard: "كرتون", clothes: "ملابس",
  crop_residue: "بقايا محاصيل", glass: "زجاج", metal: "معادن", palm_fronds: "سعف النخيل", paper: "ورق",
  plastic: "بلاستيك", shoes: "أحذية", straw: "قش وتبن", trash: "نفايات مختلطة", wood: "خشب وتقليم",
};

/** Known lengths for the reference object, metres (ISO 216 A4 sheet). */
const REFS = [
  { v: "a4l", ar: "ورقة A4 بالطول (29.7 سم)", m: 0.297 },
  { v: "a4w", ar: "ورقة A4 بالعرض (21 سم)", m: 0.21 },
  { v: "own", ar: "شي ثاني: أكتب طوله", m: NaN },
];

const STEPS = [
  { k: "reference", ar: "طرفا الشي المرجعي", color: "#b23a2e" },
  { k: "width", ar: "عرض الكومة", color: "#4688BD" },
  { k: "height", ar: "ارتفاع الكومة (من الأرض للقمة)", color: "#2f7a57" },
] as const;
type StepKey = (typeof STEPS)[number]["k"];

const pct = (p: number) => `${localDigits(String(Math.round(p * 100)))}٪`;
const num = (v: number, d = 0) => localDigits(v.toFixed(d));
const rng = (r: Range, d = 0) => `<bdi dir="ltr">${num(r.low, d)} – <b>${num(r.likely, d)}</b> – ${num(r.high, d)}</bdi>`;

export interface PhotoHooks {
  /** select this measured feedstock (English name, the lab select's value) */
  setMaterial: (name: string) => void;
  /** put this mass (kg as found) in the quantity field */
  setMass: (kg: number) => void;
}

export function mountPhoto(root: HTMLElement, hooks: PhotoHooks) {
  root.innerHTML = `
    <summary>📷 صوّر المادة: نعرف نوعها ونقدّر كميتها</summary>
    <div class="ph-in">
      <label class="ph-pick">
        <input id="ph-file" type="file" accept="image/*" capture="environment" />
        <span>التقط صورة أو اختر صورة من جهازك</span>
      </label>
      <p class="hint">الصورة تُحلَّل داخل متصفحك فقط، وما تُرفع لأي مكان.</p>
      <div id="ph-cls"></div>
      <div id="ph-qty" class="ph-qty hidden">
        <h3>كم كمية الكومة؟</h3>
        <p class="hint">حط شي طوله معروف جنب الكومة وعلى نفس المسافة من الكاميرا (مثل ورقة A4)، وصوّر الكومة من الجنب. بعدها حدّد ثلاث خطوط على الصورة: اضغط على طرف ثم الطرف الثاني.</p>
        <div class="fields">
          <label>الشي المرجعي
            <select id="ph-ref">${REFS.map((r) => `<option value="${r.v}">${r.ar}</option>`).join("")}</select>
          </label>
          <label id="ph-own-l" class="hidden">طول الشي (سم)
            <input id="ph-own" type="text" inputmode="decimal" data-num placeholder="مثلًا 100" />
          </label>
          <label>شكل المادة
            <select id="ph-form"></select>
          </label>
          <label>عمق الكومة كم ضعف عرضها؟
            <input id="ph-depth" type="text" inputmode="decimal" data-num value="1" />
          </label>
        </div>
        <div class="ph-steps" id="ph-steps">${STEPS.map((s, i) => `<button type="button" class="sample" data-k="${s.k}" style="--c:${s.color}"><i></i>${localDigits(String(i + 1))}. ${s.ar}</button>`).join("")}</div>
        <div class="ph-canvas"><canvas id="ph-canvas"></canvas></div>
        <div id="ph-out"></div>
      </div>
    </div>`;

  const $ = <T extends HTMLElement = HTMLElement>(id: string) => root.querySelector<T>(`#${id}`)!;
  const file = $<HTMLInputElement>("ph-file");
  const canvas = $<HTMLCanvasElement>("ph-canvas");
  const ctx = canvas.getContext("2d")!;

  let meta: ClassifierMeta | null = null;
  let session: Promise<ort.InferenceSession> | null = null;
  let img: ImageBitmap | null = null;
  let cat: FeedstockCategory | null = null;
  const lines: Partial<Record<StepKey, PixelLine>> = {};
  let step: StepKey = "reference";
  let pending: { x: number; y: number } | null = null;

  const load = () => {
    session ??= (async () => {
      meta = await fetch("/models/classifier.json").then((r) => r.json());
      return ort.InferenceSession.create("/models/classifier.onnx");
    })();
    return session;
  };
  // start downloading the model (16 MB) as soon as the panel is opened, not when the photo arrives
  root.addEventListener("toggle", () => { if ((root as HTMLDetailsElement).open) load().catch(() => {}); });

  async function classify(bmp: ImageBitmap): Promise<number[]> {
    const s = await load();
    const m = meta!;
    const S = m.input.center_crop, scale = m.input.resize_shorter_side / Math.min(bmp.width, bmp.height);
    const side = S / scale; // source square that becomes the 224 × 224 centre crop
    const c = new OffscreenCanvas(S, S);
    const g = c.getContext("2d")!;
    g.imageSmoothingQuality = "high";
    g.drawImage(bmp, (bmp.width - side) / 2, (bmp.height - side) / 2, side, side, 0, 0, S, S);
    const px = g.getImageData(0, 0, S, S).data;
    const x = new Float32Array(3 * S * S);
    for (let i = 0; i < S * S; i++)
      for (let ch = 0; ch < 3; ch++) x[ch * S * S + i] = (px[4 * i + ch] / 255 - m.input.mean[ch]) / m.input.std[ch];
    const out = await s.run({ [m.input.name]: new ort.Tensor("float32", x, [1, 3, S, S]) });
    return Array.from(out[m.output.name].data as Float32Array);
  }

  function choose(label: string) {
    const c = category(label);
    if (!c) return;
    cat = c;
    const proxy = proxiesOf(c)[0];
    hooks.setMaterial(proxy.name);
    root.querySelectorAll<HTMLButtonElement>(".ph-choice").forEach((b) => b.classList.toggle("on", b.dataset.l === label));
    $("ph-chosen").innerHTML = `اخترنا <b>${c.nameAr}</b> في قائمة المواد، ونستخدم تحليل أقرب مادة مقاسة لها. تقدر تغيّرها من القائمة فوق.`;
    $<HTMLSelectElement>("ph-form").innerHTML = c.bulkDensity.map((b) => `<option value="${b.form}">${b.labelAr}</option>`).join("");
    $("ph-qty").classList.remove("hidden");
    draw();
    compute();
  }

  file.addEventListener("change", async () => {
    const f = file.files?.[0];
    if (!f) return;
    const box = $("ph-cls");
    box.innerHTML = `<p class="note">جاري تحليل الصورة داخل متصفحك…</p>`;
    $("ph-qty").classList.add("hidden");
    cat = null;
    for (const k of Object.keys(lines)) delete lines[k as StepKey];
    pending = null;
    step = "reference";
    try {
      img = await createImageBitmap(f, { imageOrientation: "from-image" });
      const probs = await classify(img);
      const m = meta!;
      const ranked = m.classes.map((l, i) => ({ l, p: probs[i] })).sort((a, b) => b.p - a.p);
      const top = ranked[0];
      const farm = new Set(CATEGORIES.map((c) => c.label));
      const sure = top.p >= m.confidence_threshold;
      const farmTop = ranked.filter((r) => farm.has(r.l));
      const head = !sure
        ? `<p class="note warn">الموديل مو متأكد من هذي الصورة (أعلى ثقة ${pct(top.p)}). اختر النوع الصحيح بنفسك، أو جرّب صورة أوضح وأقرب.</p>`
        : farm.has(top.l)
          ? `<p class="ph-guess">تبان: <b>${LABEL_AR[top.l]}</b> <span class="chip good">ثقة ${pct(top.p)}</span></p>`
          : `<p class="note warn">تبان <b>${LABEL_AR[top.l]}</b> (ثقة ${pct(top.p)}). المختبر يحسب المخلفات الزراعية والخشب فقط، فاختر المادة من القائمة لو كانت غير كذا.</p>`;
      const recall = m.test.per_class_recall, support = m.test.per_class_support;
      box.innerHTML = `${head}
        <div class="ph-top">${ranked.slice(0, 3).map((r) => `<div><span>${LABEL_AR[r.l]}</span><i style="width:${Math.max(2, r.p * 100)}%"></i><b>${pct(r.p)}</b></div>`).join("")}</div>
        <p class="hint">اختر النوع الصحيح:</p>
        <div class="sample-row">${farmTop.map((r) => `<button type="button" class="sample ph-choice" data-l="${r.l}">${LABEL_AR[r.l]}</button>`).join("")}</div>
        <p class="hint" id="ph-chosen"></p>
        <p class="note">للأمانة: دقة الموديل في الاختبار ${pct(m.test.accuracy)} على كل الأنواع، لكنها ${pct(m.test.accuracy_farm_piles)} فقط على صور أكوام المزارع لأن صورها قليلة${farm.has(top.l) ? ` (لـ«${LABEL_AR[top.l]}» عرف ${localDigits(String(Math.round(recall[top.l] * support[top.l])))} من ${localDigits(String(support[top.l]))} صور اختبار)` : ""}. تأكد من النوع قبل الحساب.</p>`;
      box.querySelectorAll<HTMLButtonElement>(".ph-choice").forEach((b) => b.addEventListener("click", () => choose(b.dataset.l!)));
      if (sure && farm.has(top.l)) choose(top.l);
    } catch (e) {
      box.innerHTML = `<p class="note warn">تعذّر تحليل الصورة: ${e instanceof Error ? e.message : String(e)}</p>`;
    }
  });

  /* ---------- marking lines on the photo ---------- */
  function setStep(k: StepKey) {
    step = k;
    pending = null;
    root.querySelectorAll<HTMLButtonElement>("#ph-steps button").forEach((b) => {
      b.classList.toggle("on", b.dataset.k === k);
      b.classList.toggle("done", !!lines[b.dataset.k as StepKey]);
    });
    draw();
  }
  root.querySelectorAll<HTMLButtonElement>("#ph-steps button").forEach((b) => b.addEventListener("click", () => setStep(b.dataset.k as StepKey)));

  function draw() {
    if (!img) return;
    canvas.width = img.width;
    canvas.height = img.height;
    ctx.drawImage(img, 0, 0);
    const lw = Math.max(3, img.width / 250);
    const dot = (x: number, y: number, c: string) => { ctx.beginPath(); ctx.arc(x, y, lw * 2.2, 0, 7); ctx.fillStyle = c; ctx.fill(); ctx.lineWidth = lw / 2; ctx.strokeStyle = "#fff"; ctx.stroke(); };
    for (const s of STEPS) {
      const l = lines[s.k];
      if (!l) continue;
      ctx.beginPath(); ctx.moveTo(l.x1, l.y1); ctx.lineTo(l.x2, l.y2);
      ctx.lineWidth = lw; ctx.strokeStyle = s.color; ctx.stroke();
      dot(l.x1, l.y1, s.color); dot(l.x2, l.y2, s.color);
    }
    if (pending) dot(pending.x, pending.y, STEPS.find((s) => s.k === step)!.color);
    root.querySelectorAll<HTMLButtonElement>("#ph-steps button").forEach((b) => {
      b.classList.toggle("on", b.dataset.k === step);
      b.classList.toggle("done", !!lines[b.dataset.k as StepKey]);
    });
  }

  canvas.addEventListener("pointerdown", (e) => {
    if (!img) return;
    const r = canvas.getBoundingClientRect();
    const x = ((e.clientX - r.left) / r.width) * img.width, y = ((e.clientY - r.top) / r.height) * img.height;
    if (!pending) { pending = { x, y }; draw(); return; }
    lines[step] = { x1: pending.x, y1: pending.y, x2: x, y2: y };
    pending = null;
    const next = STEPS.find((s) => !lines[s.k]);
    if (next) step = next.k;
    draw();
    compute();
  });

  /* ---------- volume and mass ---------- */
  $<HTMLSelectElement>("ph-ref").addEventListener("change", () => {
    $("ph-own-l").classList.toggle("hidden", $<HTMLSelectElement>("ph-ref").value !== "own");
    compute();
  });
  for (const id of ["ph-own", "ph-depth"]) $(id).addEventListener("input", compute);
  $("ph-form").addEventListener("change", compute);

  function compute() {
    const out = $("ph-out");
    if (!cat) { out.innerHTML = ""; return; }
    const missing = STEPS.filter((s) => !lines[s.k]);
    if (missing.length) {
      out.innerHTML = `<p class="hint">باقي: ${missing.map((s) => s.ar).join("، ")}</p>`;
      return;
    }
    const ref = REFS.find((r) => r.v === $<HTMLSelectElement>("ph-ref").value)!;
    const refM = ref.v === "own" ? readNum($<HTMLInputElement>("ph-own").value) / 100 : ref.m;
    const k = readNum($<HTMLInputElement>("ph-depth").value);
    if (!Number.isFinite(refM) || refM <= 0) { out.innerHTML = `<p class="err">أكتب طول الشي المرجعي بالسنتيمتر</p>`; return; }
    if (!Number.isFinite(k) || k <= 0 || k > 20) { out.innerHTML = `<p class="err">عمق الكومة: رقم بين 0.1 و 20 ضعف العرض</p>`; return; }
    let size;
    try {
      size = pileSize({ referenceLengthM: refM, reference: lines.reference!, width: lines.width!, height: lines.height!, depthToWidth: [k, k] });
    } catch {
      out.innerHTML = `<p class="err">الشي المرجعي صغير جدًا في الصورة: قرّب الكاميرا أو استخدم شي أكبر</p>`;
      return;
    }
    const form = $<HTMLSelectElement>("ph-form").value as "chopped" | "whole";
    const opt = cat.bulkDensity.find((b) => b.form === form)!;
    const dens = bulkDensity(cat, form);
    const mass = pileMassKg(size.volumeM3, dens);
    out.innerHTML = `
      <div class="ph-res">
        <div><span>الأبعاد</span><b><bdi dir="ltr">${num(size.widthM, 2)} × ${num(size.heightM, 2)} م</bdi></b><small>العرض × الارتفاع</small></div>
        <div><span>الحجم</span><b>${rng(size.volumeM3, 2)} <small>م³</small></b><small>منخفض – مرجّح – مرتفع (شكل مخروط / قبة / نصف كرة)</small></div>
        ${mass
          ? `<div><span>الوزن التقريبي كما هي</span><b>${rng(mass, 0)} <small>كغ</small></b><small>الحجم × الكثافة الظاهرية لـ«${opt.labelAr}» من مصدر منشور</small></div>`
          : ""}
      </div>
      ${mass
        ? `<button type="button" class="run ph-use" id="ph-use">استخدم الوزن المرجّح (${num(mass.likely, 0)} كغ) في الحساب</button>
           <p class="hint">الوزن مدى واسع لأن الصورة وحدها ما توضّح عمق الكومة ولا مدى تراصّها. المصدر: <span translate="no">${opt.density.value ? opt.density.source : ""}</span></p>`
        : `<p class="note warn">ما عندنا كثافة ظاهرية منشورة لـ«${opt.labelAr}» بعد، فما نحسب الوزن بدل ما نخمّن. اعرف الحجم من هنا، وأدخل الوزن بنفسك في خانة الكمية.</p>`}`;
    if (mass) $("ph-use").addEventListener("click", () => hooks.setMass(Math.round(mass.likely)));
  }
}
