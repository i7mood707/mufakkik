/**
 * Model test page. Everything runs in the browser: onnxruntime-web loads the same ONNX files the app uses
 * (public/models), and the prediction code is the app's own (lib/products.ts, lib/pyrolysis.ts).
 * No server, no external AI service.
 */
import { readNum, localDigits } from "./i18n";
import { notify, SENT_AR, FAILED_AR } from "./notify";
import * as ort from "onnxruntime-web/wasm";
import { MEASURED, type MeasuredFeedstock, type Range } from "../lib/feedstock";
import { type GasifierConditions, type ProductsMeta, type ProductsResult, type RunModel } from "../lib/products";
import { bestGasifierSettings, type Goal } from "../lib/optimize";
import { stoichO2PerKg, NORMAL_M3_PER_MOL } from "../lib/equilibrium";
import { predictPyrolysis, type PyrolysisMeta } from "../lib/pyrolysis";
import { feedstockAr } from "../lib/feedstock-ar";
import type { GasSnapshot, Viewer } from "./viewer3d";
import { enhanceSelect, MATERIAL_GROUPS } from "./picker";
import { requireSession, mountUserMenu } from "./session";
import { type Offer, lastOffer, offerHead, contact, contactNote } from "./offers";
import { mountPhoto } from "./photo";

const session = requireSession();
mountUserMenu(document.getElementById("user")!, session);

// the .wasm binary is resolved by Vite from the onnxruntime-web bundle (dev and build), so it is served locally
ort.env.wasm.numThreads = 1; // no SharedArrayBuffer needed, works on any static host

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const fmt = (v: number, d = 1) => (Number.isFinite(v) ? v.toFixed(d) : "—");

/* ---------------- models ---------------- */
async function runner(url: string): Promise<RunModel> {
  const s = await ort.InferenceSession.create(url);
  return async (name, feats, rows, cols) => {
    const out = await s.run({ [name]: new ort.Tensor("float32", feats, [rows, cols]) });
    return Object.fromEntries(Object.entries(out).map(([k, t]) => [k, t.data as Float32Array]));
  };
}
const json = (u: string) => fetch(u).then((r) => {
  if (!r.ok) throw new Error(`${u}: ${r.status}`);
  return r.json();
});
const ready = Promise.all([
  runner("/models/products.onnx"), json("/models/products.json") as Promise<ProductsMeta & { reliability: Record<string, string> }>,
  runner("/models/pyrolysis.onnx"), json("/models/pyrolysis.json") as Promise<PyrolysisMeta>,
]);

/* ---------------- shared drawing ---------------- */
const GASES = [
  { k: "H2", out: "H2_vol_pct", ar: "هيدروجين H₂", unit: "٪ حجمي" },
  { k: "CO", out: "CO_vol_pct", ar: "أول أكسيد الكربون CO", unit: "٪ حجمي" },
  { k: "CO2", out: "CO2_vol_pct", ar: "ثاني أكسيد الكربون CO₂", unit: "٪ حجمي" },
  { k: "CH4", out: "CH4_vol_pct", ar: "ميثان CH₄", unit: "٪ حجمي" },
] as const;

/** Horizontal range bar on a 0..max scale; optional measured value (green inside, red outside). */
function bar(r: Range, max: number, truth?: number | null) {
  const p = (v: number) => Math.max(0, Math.min(100, (v / max) * 100));
  const inside = truth != null && truth >= r.low && truth <= r.high;
  const dot = truth == null ? "" : `<span class="dot ${inside ? "in" : "out"}" style="left:${p(truth)}%" title="القياس الحقيقي ${fmt(truth, 2)}"></span>`;
  return `<div class="bar" dir="ltr">
    <span class="band" style="left:${p(r.low)}%;width:${Math.max(0.6, p(r.high) - p(r.low))}%"></span>
    <span class="tick" style="left:${p(r.likely)}%"></span>${dot}
  </div>`;
}
const chip = (ok: boolean, yes: string, no: string) => `<span class="chip ${ok ? "good" : "warn"}">${ok ? yes : no}</span>`;

/* ---------------- TRY tab ---------------- */
// Fuel analysis is shown read-only (under "عرض تحليل الوقود"): the user picks a material, the model picks the settings.
const FUEL = [
  ["C", "كربون C", "٪ جاف"], ["H", "هيدروجين H", "٪ جاف"], ["O", "أكسجين O", "٪ جاف"], ["N", "نيتروجين N", "٪ جاف"],
  ["S", "كبريت S", "٪ جاف"], ["ash", "رماد", "٪ جاف"], ["VM", "مواد متطايرة", "٪ جاف"], ["FC", "كربون ثابت", "٪ جاف"],
  ["MC", "رطوبة", "٪ من الوزن الرطب"], ["HHV", "القيمة الحرارية HHV", "MJ/kg جاف"],
] as const;
$("fuel-fields").innerHTML = FUEL.map(([k, ar, u]) => `<label>${ar} <small>(${u})</small><input id="f-${k}" type="text" readonly /></label>`).join("");
const fin = (k: string) => $<HTMLInputElement>(`f-${k}`);

const feedSel = $<HTMLSelectElement>("feed");
// One entry per material (Arabic name first, sorted in Arabic order). A material measured several times (different
// labs or batches) shows its samples AFTER it is chosen.
const groups = new Map<string, MeasuredFeedstock[]>();
for (const m of MEASURED) groups.set(m.name, [...(groups.get(m.name) ?? []), m]);
const names = [...groups.keys()].sort((a, b) => feedstockAr(a).localeCompare(feedstockAr(b), "ar"));
feedSel.innerHTML = names.map((n) => `<option value="${n}">${feedstockAr(n)} — ${n}</option>`).join("");
let current: MeasuredFeedstock = MEASURED[0];
enhanceSelect(feedSel, { search: true, groups: MATERIAL_GROUPS });
enhanceSelect($<HTMLSelectElement>("reactor"));
enhanceSelect($<HTMLSelectElement>("goal"));

function showSamples(name: string) {
  const list = groups.get(name) ?? [];
  const box = $("samples");
  if (list.length < 2) { box.innerHTML = ""; box.classList.add("hidden"); return; }
  box.classList.remove("hidden");
  box.innerHTML = `<p>هذه المادة انقاست <b>${list.length} مرات</b> في مختبرات أو دفعات مختلفة، والفرق بينها بسيط.
      إذا ما تعرف أي وحدة أقرب لمادتك، خلّ الأولى (التفاصيل في «عرض تحليل الوقود»).</p>
    <div class="sample-row">${list.map((m, i) => `<button type="button" class="sample${m === current ? " on" : ""}" data-id="${m.id}">عيّنة ${i + 1}</button>`).join("")}</div>`;
  box.querySelectorAll<HTMLButtonElement>(".sample").forEach((b) => b.addEventListener("click", () => {
    fillFeed(list.find((m) => m.id === b.dataset.id)!);
    showSamples(name);
  }));
}
function fillFeed(m: MeasuredFeedstock) {
  current = m;
  const v: Record<string, number | null> = { ...m.ultimateDry, VM: m.proximateDry.VM, FC: m.proximateDry.FC, MC: m.moisturePct, HHV: m.hhvMJPerKgDry };
  for (const [k] of FUEL) fin(k).value = v[k] == null ? "غير منشورة" : localDigits(String(v[k]));
  $("feed-ref").innerHTML = `المصدر: <a href="${m.reference}" target="_blank" rel="noopener" translate="no">${m.reference}</a>`;
  const s = m.ultimateDry.C + m.ultimateDry.H + m.ultimateDry.O + m.ultimateDry.N + m.ultimateDry.S + m.ultimateDry.ash;
  $("sum-check").className = "sum good";
  $("sum-check").textContent = `✓ مجموع التحليل العنصري = ${fmt(s, 1)}٪`;
  // moisture is a property of the user's own pile; when the source did not publish it, ask (never invent it)
  $("mc-ask").classList.toggle("hidden", m.moisturePct != null);
  showDry();
}
function chooseMaterial(name: string) {
  fillFeed(groups.get(name)![0]);
  showSamples(name);
}
feedSel.addEventListener("change", () => chooseMaterial(feedSel.value));

function moisture(): number | null {
  if (current.moisturePct != null) return current.moisturePct;
  const v = readNum($<HTMLInputElement>("mc-own").value);
  return Number.isFinite(v) ? v : null;
}
function readMass(mc: number): { kg: number; dryKg: number } {
  const kg = readNum($<HTMLInputElement>("mass").value);
  if (!Number.isFinite(kg) || kg <= 0) throw new Error("أدخل الكمية بالكيلوغرام");
  if (kg > 1e8) throw new Error("الكمية كبيرة جدًا.");
  return { kg, dryKg: kg * (1 - mc / 100) };
}
function showDry() {
  const mc = moisture(), kg = readNum($<HTMLInputElement>("mass").value);
  $("mass-dry").textContent = mc != null && Number.isFinite(kg) ? `= ${fmt(kg * (1 - mc / 100), 0)} كغ جاف بعد طرح الرطوبة (${fmt(mc, 1)}٪)` : "";
}
$("mass").addEventListener("input", showDry);
$("mc-own").addEventListener("input", showDry);
feedSel.value = "wheat straw";
chooseMaterial("wheat straw");

// photo: guess the material type and estimate the pile's mass (src/photo.ts), then fill the same form
mountPhoto($("photo"), {
  setMaterial: (name) => {
    if (!groups.has(name)) return;
    feedSel.value = name;
    chooseMaterial(name);
  },
  setMass: (kg) => {
    const m = $<HTMLInputElement>("mass");
    m.value = String(kg);
    showDry();
    m.scrollIntoView({ behavior: "smooth", block: "center" });
    m.classList.add("flash");
    setTimeout(() => m.classList.remove("flash"), 1200);
  },
});

let proc: "gas" | "pyro" = "gas";
let lastSnap: GasSnapshot | null = null;
document.querySelectorAll<HTMLButtonElement>("#proc button").forEach((b) =>
  b.addEventListener("click", () => {
    proc = b.dataset.p as "gas" | "pyro";
    document.querySelectorAll("#proc button").forEach((x) => x.classList.toggle("on", x === b));
    $("cond-gas").classList.toggle("hidden", proc !== "gas");
    $("cond-pyro-hint").style.display = proc === "pyro" ? "" : "none";
  }));

const FEAT_AR: Record<string, string> = {
  C_pct: "الكربون", H_pct: "الهيدروجين", N_pct: "النيتروجين", S_pct: "الكبريت", O_pct: "الأكسجين", ash_pct: "الرماد",
  VM_pct: "المواد المتطايرة", FC_pct: "الكربون الثابت", MC_pct: "الرطوبة", moisture_pct: "الرطوبة", HHV_MJ_per_kg: "HHV",
  T_K: "الحرارة (K)", T_C: "الحرارة (°C)", SR: "ER", SA: "SA", SBR: "SBR", HC_fuel: "H/C", OC_fuel: "O/C",
  O2agent_per_C: "أكسجين العامل لكل C", H2O_per_C: "الماء لكل C", O_total_per_C: "مجموع O لكل C", H_total_per_C: "مجموع H لكل C",
  heating_rate_C_per_min: "معدل التسخين", residence_time_min: "زمن البقاء", particle_size_mm: "حجم الحبيبات",
};
const arRange = (s: string) => s
  .replace(/^gas yield: (.*) outside the runs where gas yield was measured$/, "كمية الغاز: $1 خارج نطاق التجارب التي قيست فيها كمية الغاز")
  .replace("(data", "(بيانات التدريب")
  .replace(/[A-Za-z][A-Za-z0-9_]*/g, (k) => FEAT_AR[k] ?? k);

/** air for a setting, normal m³ per kg dry fuel: O2 = ER × stoichiometric O2, air = O2 / 0.20946 (molar O2 in air) */
const airNm3PerKg = (u: MeasuredFeedstock["ultimateDry"], SR: number) => ((SR * stoichO2PerKg(u) * 1000) / 31.998 / 0.20946) * NORMAL_M3_PER_MOL;
const settingText = (c: GasifierConditions) =>
  `حرارة <bdi>${fmt(c.T_K - 273.15, 0)}°C</bdi> · ER <bdi>${fmt(c.SR, 3)}</bdi> · ${c.SBR ? `بخار <bdi>${fmt(c.SBR, 2)}</bdi> كغ/كغ` : "بدون بخار"}`;

/** Short result shown first: totals for the user's quantity and the likely gas mix, each with its range. */
function renderGasSummary(p: ProductsResult, feed: MeasuredFeedstock, kg: number, dryKg: number, flagged: boolean) {
  const fuelKWh = feed.hhvMJPerKgDry / 3.6;
  const kwh: Range = { low: Math.min(p.gasKWhPerKg.low, fuelKWh), likely: Math.min(p.gasKWhPerKg.likely, fuelKWh), high: Math.min(p.gasKWhPerKg.high, fuelKWh) };
  const span = (lo: number, hi: number, d: number) => `المدى <bdi dir="ltr">${fmt(lo, d)} – ${fmt(hi, d)}</bdi>`;
  return `
    <div class="sum">
      <div class="res-head"><h2>النتيجة لكميتك</h2><span class="conf">مستوى الثقة: مدى ~80٪</span></div>
      <p class="hint">${fmt(kg, 0)} كغ كما هي = ${fmt(dryKg, 0)} كغ جاف. الرقم الكبير هو المرجّح، وتحته المدى</p>
      <div class="sum-total">
        <div><span>الطاقة الكلية في الغاز</span><b><bdi>${fmt(kwh.likely * dryKg, 0)}</bdi> <small>kWh</small></b><em>${span(kwh.low * dryKg, kwh.high * dryKg, 0)}</em><small>طاقة كيميائية قبل كفاءة المحرك أو المولّد</small></div>
        <div><span>الغاز الكلي</span><b><bdi>${fmt(p.gasNm3PerKg.likely * dryKg, 0)}</bdi> <small>Nm³</small></b><em>${span(p.gasNm3PerKg.low * dryKg, p.gasNm3PerKg.high * dryKg, 0)}</em></div>
      </div>
      <div class="sum-gases">
        ${GASES.map((g) => {
          const r = p.volPct[g.k];
          const name = g.ar.split(" ").slice(0, -1).join(" "), sym = g.ar.split(" ").at(-1);
          return `<div><span>${name} <bdi>${sym}</bdi></span><b><bdi>${fmt(r.likely)}</bdi>٪</b><em>${span(r.low, r.high, 1)}</em></div>`;
        }).join("")}
      </div>
      ${flagged ? `<p class="note warn">بعض القيم تقديرية أو خارج نطاق بيانات التدريب، والتفاصيل في الأسفل</p>` : ""}
    </div>`;
}
/** Collapsible "full details" block under the summary. */
const more = (inner: string) => `<details class="more"><summary><span class="m-show">إظهار التفاصيل الكاملة</span><span class="m-hide">إخفاء التفاصيل</span></summary><div class="more-in">${inner}</div></details>`;

function renderGas(p: ProductsResult, feed: MeasuredFeedstock, kg: number, dryKg: number, rel: Record<string, string>) {
  const ext = examStats;
  const fuelKWh = feed.hhvMJPerKgDry / 3.6; // chemical energy of 1 kg dry fuel (HHV), kWh
  const capped = p.gasKWhPerKg.high > fuelKWh;
  const kwh: Range = { low: Math.min(p.gasKWhPerKg.low, fuelKWh), likely: Math.min(p.gasKWhPerKg.likely, fuelKWh), high: Math.min(p.gasKWhPerKg.high, fuelKWh) };
  return `
    <div class="res-head"><h2>الغاز المتوقع بهذه الإعدادات</h2><span class="conf">مستوى الثقة: مدى ~80٪</span></div>
    <p class="hint">غاز جاف بدون N₂. الشريط = المدى (منخفض → مرتفع)، والخط = القيمة المرجّحة.</p>
    ${GASES.map((g) => {
      const r = p.volPct[g.k];
      const s = ext?.[g.out];
      return `<div class="gas">
        <div class="gas-top"><b>${g.ar}</b>${chip(rel[g.out] === "better_than_average", "مثبت أفضل من المتوسط", "تقدير تقريبي")}</div>
        ${bar(r, 70)}
        <div class="nums"><span>منخفض <b>${fmt(r.low)}</b></span><span>مرجّح <b>${fmt(r.likely)}</b></span><span>مرتفع <b>${fmt(r.high)}</b></span><span class="u">${g.unit}</span></div>
        ${s ? `<div class="ext">في الامتحان على أجهزة لم يرها: الحقيقة داخل المدى في ${Math.round(s.inside * 100)}٪ من التجارب</div>` : ""}
      </div>`;
    }).join("")}
    <div class="energy">
      <div><span>كمية الغاز</span><b>${fmt(p.gasNm3PerKg.low, 2)} – <em>${fmt(p.gasNm3PerKg.likely, 2)}</em> – ${fmt(p.gasNm3PerKg.high, 2)}</b><small>Nm³ لكل كغ جاف</small></div>
      <div><span>طاقة الغاز</span><b>${fmt(kwh.low, 2)} – <em>${fmt(kwh.likely, 2)}</em> – ${fmt(kwh.high, 2)}</b><small>kWh لكل كغ جاف</small></div>
    </div>
    ${capped ? `<p class="note warn">الحد الأعلى لطاقة الغاز تجاوز طاقة الوقود نفسه (${fmt(fuelKWh, 2)} kWh/kg) فحُدّ بها.</p>` : ""}
    ${p.reactorNoteAr ? `<p class="note">${p.reactorNoteAr}.</p>` : ""}
    ${p.noteAr ? `<p class="note">${p.noteAr}.</p>` : ""}
    ${p.outOfRange.length ? `<div class="note warn"><b>خارج نطاق بيانات التدريب (ثق بالنتيجة أقل):</b><ul>${p.outOfRange.map((s) => `<li>${arRange(s)}</li>`).join("")}</ul></div>` : ""}`;
}

/* ---------------- progress ring ----------------
 * Shown in the results panel while the model runs. It creeps toward 90 % on its own, finishes to 100 % once the work is
 * done, and never ends sooner than MIN_MS so the steps can be read. */
const MIN_MS = 1500;
const RING_C = 2 * Math.PI * 52;
const toArDigits = (n: number) => n.toLocaleString("ar-SA", { useGrouping: false });
function progressRing(box: HTMLElement, steps: string[]) {
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  box.classList.remove("res-in");
  box.innerHTML = `<div class="prog" role="status" aria-live="polite">
    <div class="prog-ring">
      <svg viewBox="0 0 120 120" aria-hidden="true">
        <circle class="prog-track" cx="60" cy="60" r="52" />
        <circle class="prog-bar" cx="60" cy="60" r="52" stroke-dasharray="${RING_C}" stroke-dashoffset="${RING_C}" />
      </svg>
      <div class="prog-pct"><b>٠</b><span>٪</span></div>
    </div>
    <ol class="prog-steps">${steps.map((s) => `<li><i></i>${s}</li>`).join("")}</ol>
  </div>`;
  const bar = box.querySelector<SVGCircleElement>(".prog-bar")!;
  const pct = box.querySelector(".prog-pct b")!;
  const items = [...box.querySelectorAll(".prog-steps li")];
  const t0 = performance.now();
  let value = 0, finished = false, raf = 0;
  let resolve!: () => void;
  const ended = new Promise<void>((r) => (resolve = r));
  const draw = () => {
    bar.setAttribute("stroke-dashoffset", String(RING_C * (1 - value / 100)));
    pct.textContent = toArDigits(Math.round(value));
    const at = Math.min(items.length - 1, Math.floor((value / 100) * items.length));
    items.forEach((li, i) => (li.className = i < at || value >= 100 ? "done" : i === at ? "on" : ""));
  };
  const tick = (now: number) => {
    const t = now - t0;
    const target = finished && t >= MIN_MS ? 100 : 90 * (1 - Math.exp(-t / 650));
    value += (target - value) * (reduce ? 1 : 0.12);
    if (target === 100 && value > 99.6) value = 100;
    draw();
    if (value >= 100) { setTimeout(resolve, reduce ? 0 : 280); return; }
    raf = requestAnimationFrame(tick);
  };
  raf = requestAnimationFrame(tick);
  return {
    /** resolves once the ring has reached 100 % */
    finish: () => { finished = true; return ended; },
    cancel: () => cancelAnimationFrame(raf),
  };
}
/** put the finished results in the panel with a soft fade */
function reveal(box: HTMLElement, html: string) {
  box.innerHTML = html;
  box.classList.remove("res-in");
  void box.offsetWidth;
  box.classList.add("res-in");
}

$("form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("form-err").textContent = "";
  const box = $("results");
  const btn = $<HTMLButtonElement>("run");
  if (btn.disabled) return;
  let ring: ReturnType<typeof progressRing> | undefined;
  try {
    const mc = moisture();
    if (mc == null) throw new Error("هذه المادة رطوبتها غير منشورة: أدخل رطوبة مادتك");
    if (mc < 0 || mc >= 90) throw new Error("الرطوبة يجب أن تكون بين 0 و 90٪");
    const feed: MeasuredFeedstock = { ...current, name: feedstockAr(current.name), moisturePct: mc };
    const { kg, dryKg } = readMass(mc);
    btn.disabled = true;
    ring = progressRing(box, proc === "gas"
      ? ["قراءة تحليل الوقود", "التوازن الكيميائي وموازنة العناصر", "تجربة مئات إعدادات التشغيل", "حساب نطاقات الثقة"]
      : ["قراءة تحليل الوقود", "تجربة درجات الحرارة", "مقارنة الفحم والزيت الحيوي", "حساب نطاقات الثقة"]);
    if (matchMedia("(max-width: 900px)").matches) box.scrollIntoView({ behavior: "smooth", block: "start" });
    const [runP, metaP, runY, metaY] = await ready;
    let out = "";
    // results that belong to an offer from the offers page get its strip on top (contact the seller)
    const top = activeOffer && feedSel.value === activeOffer.name && readNum($<HTMLInputElement>("mass").value) === activeOffer.tons * 1000 ? offerHead(activeOffer) : "";
    if (proc === "gas") {
      const reactor = $<HTMLSelectElement>("reactor").value as GasifierConditions["reactor"];
      const goal = $<HTMLSelectElement>("goal").value as Goal;
      const steam = $<HTMLInputElement>("steam").checked;
      const res = await bestGasifierSettings(runP, metaP, feed, mc, { reactor, steam, goal });
      if (!res) {
        await ring.finish();
        reveal(box, top + `<h2>ما لقينا إعدادات مناسبة</h2><p class="note warn">لهذه المادة بهذه الرطوبة، كل الإعدادات تقع خارج نطاق بيانات الموديل، فما نعطي رقمًا بدل ما نخمّن.</p>`);
        return;
      }
      const b = res.best.cond;
      const air = airNm3PerKg(feed.ultimateDry, b.SR);
      const goalAr = goal === "energy" ? "أكبر طاقة من الغاز" : "أعلى نسبة هيدروجين";
      const scoreText = (c: { result: ProductsResult }) =>
        goal === "energy" ? `<bdi>${fmt(c.result.gasKWhPerKg.likely, 2)} kWh</bdi> لكل كغ جاف` : `هيدروجين <bdi>${fmt(c.result.volPct.H2.likely, 1)}٪</bdi>`;
      const flagged = res.best.result.outOfRange.length > 0 || (goal === "energy" && !res.yieldInsideData);
      out = `
        <div class="best">
          <div class="best-head">أفضل إعدادات لـ «${goalAr}»</div>
          <div class="best-grid">
            <div><span>درجة الحرارة</span><b>${fmt(b.T_K - 273.15, 0)}°C</b></div>
            <div><span>نسبة الهواء ER</span><b>${fmt(b.SR, 3)}</b><small>${fmt(air * dryKg, 0)} Nm³ هواء لكميتك</small></div>
            <div><span>البخار</span><b>${b.SBR ? fmt(b.SBR, 2) + " كغ/كغ" : "بدون"}</b>${b.SBR ? `<small>${fmt(b.SBR * dryKg, 0)} كغ بخار لكميتك</small>` : ""}</div>
          </div>
        </div>
        ${renderGasSummary(res.best.result, feed, kg, dryKg, flagged)}
        ${more(`
          <h3 class="more-h">عن الإعدادات</h3>
          <p class="more-p">هذه الإعدادات لكل كيلو وقود، فلا تتغير مع الكمية. الكمية تغيّر الإجماليات فقط: الغاز الكلي والطاقة الكلية وكمية الهواء${b.SBR ? " والبخار" : ""} لكميتك. الهواء: ${fmt(air, 2)} Nm³ لكل كغ جاف.</p>
          <p class="more-p">جرّب الموديل ${res.tried} إعدادًا، منها ${res.valid} داخل نطاق بياناته، واختار هذا. هذا أفضل تخمين للموديل، وليس ضمانًا: ابدأ منه وجرّب حوله على جهازك.</p>
          ${res.alternatives.length ? `<div class="alts-l"><b>بدائل</b>
            <div>الأفضل: ${settingText(b)} ← ${scoreText(res.best)}</div>
            ${res.alternatives.map((a) => `<div>${settingText(a.cond)} ← ${scoreText(a)}</div>`).join("")}
            ${res.alternatives.every((a) => (res.best.score - a.score) / res.best.score < 0.03)
              ? `<div class="close">الفرق بين هذه الإعدادات أقل من 3٪ حسب الموديل، يعني ما فيه فرق حقيقي بينها: اختر الأسهل تشغيلًا لجهازك.</div>` : ""}
          </div>` : ""}
          ${goal === "energy" && !res.yieldInsideData ? `<p class="note warn">لهذه المادة، كمية الغاز خارج نطاق التجارب التي قيست فيها، فترتيب الطاقة تقريبي أكثر.</p>` : ""}
          ${b.SBR ? `<p class="note">البخار يحتاج طاقة لتوليده، وهي غير محسوبة هنا. وكلما قلّ الهواء قلّت الحرارة التي يولّدها المغوّز بنفسه، فتأكد أن جهازك يحافظ على الحرارة بهذه الإعدادات.</p>` : ""}
          ${renderGas(res.best.result, feed, kg, dryKg, metaP.reliability)}`)}`;
      const pr = res.best.result, cap = feed.hhvMJPerKgDry / 3.6;
      const kpk = { low: Math.min(pr.gasKWhPerKg.low, cap), likely: Math.min(pr.gasKWhPerKg.likely, cap), high: Math.min(pr.gasKWhPerKg.high, cap) };
      lastSnap = {
        feedAr: feed.name, goalAr, reactorAr: $<HTMLSelectElement>("reactor").selectedOptions[0].text,
        T_C: b.T_K - 273.15, ER: b.SR, SBR: b.SBR,
        vol: { H2: pr.volPct.H2.likely, CO: pr.volPct.CO.likely, CO2: pr.volPct.CO2.likely, CH4: pr.volPct.CH4.likely },
        kwhPerKg: kpk,
        kwhTotal: { low: kpk.low * dryKg, likely: kpk.likely * dryKg, high: kpk.high * dryKg },
        nm3Total: { low: pr.gasNm3PerKg.low * dryKg, likely: pr.gasNm3PerKg.likely * dryKg, high: pr.gasNm3PerKg.high * dryKg },
        kg, dryKg,
      };
      viewer?.setData(lastSnap);
    } else {
      // pyrolysis: try temperatures, unknown rig details left out (the model accepts them as missing)
      const Ts = [350, 400, 450, 500, 550, 600, 650, 700];
      const rows = [] as { T: number; p: Awaited<ReturnType<typeof predictPyrolysis>> }[];
      for (const T of Ts) rows.push({ T, p: await predictPyrolysis(runY, metaY, feed, { T_C: T }, mc) });
      const bestChar = rows.reduce((a, b) => (b.p.biochar.likely > a.p.biochar.likely ? b : a));
      const r = (x: Range) => `${fmt(x.low, 0)}–<em>${fmt(x.likely, 0)}</em>–${fmt(x.high, 0)}`;
      out = `
        <div class="best">
          <div class="best-head">أكثر فحم حيوي عند <b><bdi>${bestChar.T}°C</bdi></b>، حوالي <bdi>${fmt((bestChar.p.biochar.likely * kg) / 100, 0)}</bdi> كغ لكميتك</div>
        </div>
        <table class="pyro-table"><thead><tr><th>الحرارة</th><th>فحم حيوي (٪)</th><th>زيت حيوي (٪)</th><th>فحم لكميتك (كغ)</th></tr></thead><tbody>
          ${rows.map((x) => `<tr class="${x === bestChar ? "on" : ""}"><td>${x.T}°C</td><td dir="ltr">${r(x.p.biochar)}</td><td dir="ltr">${r(x.p.bioOil)}</td><td>${fmt((x.p.biochar.likely * kg) / 100, 0)}</td></tr>`).join("")}
        </tbody></table>
        <p class="hint">منخفض–<b>مرجّح</b>–مرتفع، مستوى الثقة: مدى ~80٪. ٪ من وزن المادة كما هي.</p>
        ${more(`
          <p class="more-p">الحرارة الأقل تعطي فحمًا أكثر لكنه أقل تفحّمًا، والأعلى تعطي فحمًا أقل وأكثر كربونًا (جودة الفحم ليست ضمن الموديل). الموديل جرّب ${Ts.length} درجات حرارة. الفحم الحيوي توقعه مثبت أفضل من المتوسط؛ الزيت الحيوي تقريبي لأنه يعتمد على المكثفات في جهازك.</p>
          ${rows[0].p.notesAr.map((n) => `<p class="note">${n}.</p>`).join("")}`)}`;
    }
    await ring.finish();
    reveal(box, top + out);
  } catch (err) {
    ring?.cancel();
    if (ring) box.innerHTML = `<div class="empty">اختر المادة ونوع جهازك ثم اضغط «حلّل واقترح أفضل إعدادات»</div>`;
    $("form-err").textContent = err instanceof Error ? err.message : String(err);
  } finally {
    btn.disabled = false;
  }
});

/* ---------------- EXAM tab ---------------- */
interface Run {
  id: string; study: string; feedstock: string; T_C: number; ER: number; SBR: number; flags: string;
  features: (number | null)[]; measured: Record<"H2" | "CO" | "CO2" | "CH4" | "gas", number | null>;
  /** extra range margin per output, computed without this run's own rig (ml/recalibrate_new_rig.py) */
  held_out_margin?: Record<string, number>;
  /** gasifier type of the rig, and the type shift computed without this run's own rig (ml/reactor_offset.py) */
  reactor?: "fluidized" | "downdraft"; held_out_offset?: Record<string, number>;
}
interface Exam { order: string[]; train_mean: Record<string, number>; runs: Run[] }
type Stat = { mae: number; base: number; inside: number; n: number };
let examStats: Record<string, Stat> | null = null;

const TARGETS = [...GASES.map((g) => ({ k: g.k, out: g.out, ar: g.ar, max: 70, d: 1 })),
  { k: "gas", out: "gas_yield_m3_per_kg", ar: "كمية الغاز (Nm³/kg)", max: 3, d: 2 }] as const;

async function exam() {
  const [runP, metaP] = await ready;
  const ex: Exam = await json("/data/external_test.json");
  if (ex.order.join() !== metaP.input.order.join()) throw new Error("ترتيب المدخلات لا يطابق الموديل");
  const cols = ex.order.length;
  const x = Float32Array.from(ex.runs.flatMap((r) => r.features.map((v) => (v == null ? NaN : v))));
  const out = await runP(metaP.input.name, x, ex.runs.length, cols);
  // model output as ml/external_test.py scores it, plus the widened-range margin learned from the OTHER rigs only
  const pred = (i: number, o: string): Range => {
    const m = ex.runs[i].held_out_margin?.[o] ?? 0, d = ex.runs[i].held_out_offset?.[o] ?? 0;
    if (!m && !d) return { low: out[o][3 * i], likely: out[o][3 * i + 1], high: out[o][3 * i + 2] };
    return { low: Math.max(0, out[o][3 * i] - m + d), likely: Math.max(0, out[o][3 * i + 1] + d), high: out[o][3 * i + 2] + m + d };
  };

  examStats = {};
  for (const t of TARGETS) {
    let ae = 0, be = 0, inn = 0, n = 0;
    ex.runs.forEach((r, i) => {
      const y = r.measured[t.k];
      if (y == null) return;
      const p = pred(i, t.out);
      ae += Math.abs(p.likely - y); be += Math.abs(ex.train_mean[t.k] - y); inn += +(y >= p.low && y <= p.high); n++;
    });
    examStats[t.out] = { mae: ae / n, base: be / n, inside: inn / n, n };
  }
  const studies = [...new Set(ex.runs.map((r) => r.study))];
  $("scores").innerHTML = `
    <div class="score-meta">${ex.runs.length} تجربة من ${studies.length} دراسات (${new Set(studies.map((s) => s.split(" ")[0])).size} أجهزة) — لم تدخل التدريب</div>` +
    TARGETS.map((t) => {
      const s = examStats![t.out];
      // within ±10 % of the average-guess error is called "about the same": with 35 runs a smaller gap is not evidence
      const ratio = s.mae / s.base;
      const verdict = ratio < 0.9 ? `<span class="chip good">أفضل من التخمين</span>`
        : ratio <= 1.1 ? `<span class="chip warn">قريب من التخمين (الفرق أقل من 10٪)</span>`
        : `<span class="chip bad">أسوأ من التخمين</span>`;
      const cls = s.inside >= 0.75 ? "good" : s.inside >= 0.5 ? "mid" : "bad";
      return `<div class="score card">
        <h3>${t.ar}</h3>
        <div class="big ${cls}">${Math.round(s.inside * 100)}٪</div>
        <div class="lbl">الحقيقة داخل المدى (الهدف ~80٪)</div>
        <div class="row"><span>خطأ الموديل</span><b>${fmt(s.mae, t.d)}</b></div>
        <div class="row"><span>خطأ التخمين بالمتوسط</span><b>${fmt(s.base, t.d)}</b></div>
        ${verdict}
        <div class="lbl">${s.n} تجربة</div>
      </div>`;
    }).join("");

  const sel = $<HTMLSelectElement>("study");
  sel.innerHTML = `<option value="">كل الدراسات (${ex.runs.length})</option>` +
    studies.map((s) => `<option value="${s}" translate="no">${s} (${localDigits(String(ex.runs.filter((r) => r.study === s).length))})</option>`).join("");
  const draw = () => {
    $("runs").innerHTML = ex.runs.map((r, i) => ({ r, i })).filter(({ r }) => !sel.value || r.study === sel.value).map(({ r, i }) => `
      <div class="run">
        <div class="run-head"><b translate="no">${r.study}</b><span>${feedstockAr(r.feedstock)}</span><span class="rtype">${r.reactor === "downdraft" ? "سفلي السحب" : "طبقة مميعة"}</span>
          <span class="cond">${fmt(r.T_C, 0)}°C · ER ${fmt(r.ER, 2)} · بخار ${fmt(r.SBR, 2)}</span></div>
        <div class="run-gases">${TARGETS.filter((t) => r.measured[t.k] != null).map((t) => {
          const p = pred(i, t.out), y = r.measured[t.k]!;
          const inside = y >= p.low && y <= p.high;
          return `<div class="mini"><div class="mini-top"><span>${t.ar}</span><span class="${inside ? "in" : "out"}">حقيقي ${fmt(y, t.d)} · توقع من ${fmt(p.low, t.d)} إلى ${fmt(p.high, t.d)}</span></div>${bar(p, t.max, y)}</div>`;
        }).join("")}</div>
        ${r.flags ? `<div class="flags">ملاحظة التحويل: <span translate="no">${r.flags}</span></div>` : ""}
      </div>`).join("");
  };
  sel.onchange = draw;
  draw();
}
exam().catch((e) => ($("scores").innerHTML = `<div class="empty err">تعذّر تشغيل الامتحان: ${e.message ?? e}</div>`));

/* ---------------- tabs ---------------- */
function openTab(name: string) {
  document.querySelectorAll<HTMLButtonElement>(".tab").forEach((x) => x.classList.toggle("active", x.dataset.tab === name));
  document.querySelectorAll<HTMLElement>("main > .panel").forEach((p) => p.classList.toggle("hidden", p.id !== `tab-${name}`));
  if (name === "d3") open3d();
}
document.querySelectorAll<HTMLButtonElement>(".tab").forEach((b) => b.addEventListener("click", () => openTab(b.dataset.tab!)));

/* ---------------- an offer sent from the offers page ---------------- */
let activeOffer: Offer | null = null;
function analyseOffer(o: Offer) {
  activeOffer = o;
  feedSel.value = o.name;
  chooseMaterial(o.name);
  $<HTMLInputElement>("mass").value = String(o.tons * 1000);
  showDry();
  (document.querySelector<HTMLButtonElement>('#proc button[data-p="gas"]'))?.click();
  openTab("try");
  if (moisture() == null) {
    $("form-err").textContent = "رطوبة هذه المادة غير منشورة: أدخل رطوبة المادة من العارض ثم اضغط «حلّل»";
    $<HTMLInputElement>("mc-own").focus();
    return;
  }
  ($("form") as HTMLFormElement).requestSubmit();
}
if (new URLSearchParams(location.search).has("offer")) {
  history.replaceState(null, "", location.pathname);
  const o = lastOffer();
  if (o && groups.has(o.name)) analyseOffer(o);
}
$("results").addEventListener("click", (e) => {
  const btn = (e.target as HTMLElement).closest<HTMLButtonElement>(".oh-contact");
  const head = btn?.closest<HTMLElement>(".offer-head");
  const o = head && activeOffer?.id === head.dataset.id ? activeOffer : null;
  if (!btn || !head || !o) return;
  contact(o, session.name);
  btn.disabled = true;
  btn.textContent = "تم طلب التواصل";
  const note = head.nextElementSibling as HTMLElement;
  note.innerHTML = contactNote(o);
  note.hidden = false;
  notify({ type: "offer-contact", material: feedstockAr(o.name), tons: o.tons, city: o.city, seller: o.seller, demo: !o.real, phone: o.phone.replace(/\D/g, ""), by: session.name })
    .then((ok) => note.insertAdjacentHTML("beforeend", ` <b>${ok ? SENT_AR : FAILED_AR}</b>`));
});

/* ---------------- 3D tab ---------------- */
let viewer: Viewer | undefined;
let viewerLoading: Promise<void> | undefined;
let autoRan = false;
// the 3D device starts loading with the page (behind the intro screen), not when its tab is opened
function load3d() {
  viewerLoading ??= (async () => {
    const { mountViewer } = await import("./viewer3d");
    viewer = await mountViewer($("viewer"), { caption: $("v-caption"), steps: $("v-steps"), legend: $("v-legend"), labels: $("v-labels") });
    $("v-loading").remove();
    if (lastSnap) viewer.setData(lastSnap);
  })().catch((e) => { $("v-loading").textContent = `تعذّر تحميل العرض ثلاثي الأبعاد: ${e.message ?? e}`; });
  return viewerLoading;
}
function open3d() {
  load3d().then(() => {
    viewer?.resize();
    // first visit with no run yet: run the model with the current choices so the 3D has gas numbers
    if (!lastSnap && !autoRan && proc === "gas" && !$("tab-d3").classList.contains("hidden")) { autoRan = true; ($("form") as HTMLFormElement).requestSubmit(); }
  });
  viewer?.resize();
}
if (document.documentElement.classList.contains("i3-pending")) import("./intro3d").then((m) => m.playIntro()).catch(() => document.documentElement.classList.remove("i3-pending"));
load3d();
$("v-play").addEventListener("click", () => {
  const on = viewer?.toggleTour();
  $("v-play").textContent = on ? "⏸ إيقاف الجولة" : "▶ جولة تلقائية";
});
$("viewer").addEventListener("tourstop", () => ($("v-play").textContent = "▶ جولة تلقائية"));
