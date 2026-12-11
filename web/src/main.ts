/**
 * Model test page. Everything runs in the browser: onnxruntime-web loads the same ONNX files the app uses
 * (public/models), and the prediction code is the app's own (lib/products.ts, lib/pyrolysis.ts).
 * No server, no external AI service.
 */
import * as ort from "onnxruntime-web/wasm";
import { MEASURED, type MeasuredFeedstock, type Range } from "../lib/feedstock";
import { predictProducts, type ProductsMeta, type RunModel } from "../lib/products";
import { predictPyrolysis, type PyrolysisMeta } from "../lib/pyrolysis";
import { hhvDry } from "../lib/hhv";
import { feedstockAr } from "../lib/feedstock-ar";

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
const FUEL = [
  ["C", "كربون C", "٪ جاف"], ["H", "هيدروجين H", "٪ جاف"], ["O", "أكسجين O", "٪ جاف"], ["N", "نيتروجين N", "٪ جاف"],
  ["S", "كبريت S", "٪ جاف"], ["ash", "رماد", "٪ جاف"], ["VM", "مواد متطايرة", "٪ جاف"], ["FC", "كربون ثابت", "٪ جاف"],
  ["MC", "رطوبة", "٪ من الوزن الرطب"], ["HHV", "القيمة الحرارية HHV", "MJ/kg جاف"],
] as const;
$("fuel-fields").innerHTML = FUEL.map(([k, ar, u]) => `<label>${ar} <small>(${u})</small><input id="f-${k}" type="number" step="any" /></label>`).join("");

const feedSel = $<HTMLSelectElement>("feed");
// One entry per material (Arabic name first, sorted in Arabic order). A material measured several times (different
// labs or batches) shows its samples AFTER it is chosen, so the user picks the one closest to their own material.
const groups = new Map<string, MeasuredFeedstock[]>();
for (const m of MEASURED) groups.set(m.name, [...(groups.get(m.name) ?? []), m]);
const names = [...groups.keys()].sort((a, b) => feedstockAr(a).localeCompare(feedstockAr(b), "ar"));
feedSel.innerHTML = `<option value="">— إدخال يدوي —</option>` +
  names.map((n) => `<option value="${n}">${feedstockAr(n)} — ${n}</option>`).join("");
let current: MeasuredFeedstock | undefined;

function showSamples(name: string) {
  const list = groups.get(name) ?? [];
  const box = $("samples");
  if (list.length < 2) { box.innerHTML = ""; box.classList.add("hidden"); return; }
  box.classList.remove("hidden");
  box.innerHTML = `<p>هذه المادة انقاست <b>${list.length} مرات</b> في مختبرات أو دفعات مختلفة، والأرقام تختلف قليلًا.
      اختر الأقرب لمادتك (أو عدّل الأرقام تحت إذا عندك تحليلك):</p>
    <div class="sample-list">${list.map((m, i) => `
      <button type="button" class="sample${m === current ? " on" : ""}" data-id="${m.id}">
        <b>عيّنة ${i + 1}</b>
        <span>كربون ${fmt(m.ultimateDry.C, 1)}٪ · رماد ${fmt(m.ultimateDry.ash, 1)}٪ · رطوبة ${m.moisturePct == null ? "غير منشورة" : fmt(m.moisturePct, 1) + "٪"}</span>
      </button>`).join("")}</div>`;
  box.querySelectorAll<HTMLButtonElement>(".sample").forEach((b) => b.addEventListener("click", () => {
    fillFeed(list.find((m) => m.id === b.dataset.id));
    showSamples(name);
    showDry();
  }));
}
function chooseMaterial(name: string) {
  fillFeed(groups.get(name)?.[0]);
  showSamples(name);
}
const fin = (k: string) => $<HTMLInputElement>(`f-${k}`);

function fillFeed(m: MeasuredFeedstock | undefined) {
  current = m;
  const v: Record<string, number | null> = m
    ? { ...m.ultimateDry, VM: m.proximateDry.VM, FC: m.proximateDry.FC, MC: m.moisturePct, HHV: m.hhvMJPerKgDry }
    : {};
  for (const [k] of FUEL) fin(k).value = v[k] == null ? "" : String(v[k]);
  $("feed-ref").innerHTML = m
    ? `المصدر: <a href="${m.reference}" target="_blank" rel="noopener">${m.reference}</a>${m.moisturePct == null ? " — <b>الرطوبة غير منشورة: أدخلها بنفسك</b>" : ""}`
    : "أدخل تحليل وقودك (أساس جاف).";
  sumCheck();
}
function sumCheck() {
  const s = ["C", "H", "O", "N", "S", "ash"].reduce((a, k) => a + (parseFloat(fin(k).value) || 0), 0);
  $("sum-check").textContent = s ? `مجموع C+H+O+N+S+رماد = ${fmt(s, 1)}٪ ${Math.abs(s - 100) > 2 ? "⚠️ يجب أن يكون قريبًا من 100" : "✓"}` : "";
}
feedSel.addEventListener("change", () => chooseMaterial(feedSel.value));
$("fuel-fields").addEventListener("input", sumCheck);
$("hhv-calc").addEventListener("click", () => {
  const u = Object.fromEntries(["C", "H", "O", "N", "S", "ash"].map((k) => [k, parseFloat(fin(k).value) || 0]));
  fin("HHV").value = hhvDry(u as never).toFixed(2);
});
feedSel.value = "wheat straw";
chooseMaterial("wheat straw");

let proc: "gas" | "pyro" = "gas";
document.querySelectorAll<HTMLButtonElement>("#proc button").forEach((b) =>
  b.addEventListener("click", () => {
    proc = b.dataset.p as "gas" | "pyro";
    document.querySelectorAll("#proc button").forEach((x) => x.classList.toggle("on", x === b));
    $("cond-gas").classList.toggle("hidden", proc !== "gas");
    $("cond-pyro").classList.toggle("hidden", proc !== "pyro");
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

function readFeed(): { feed: MeasuredFeedstock; mc: number } {
  const n = (k: string) => {
    const v = parseFloat(fin(k).value);
    if (!Number.isFinite(v)) throw new Error(`أدخل قيمة: ${FUEL.find((f) => f[0] === k)![1]}`);
    return v;
  };
  const feed: MeasuredFeedstock = {
    id: current?.id ?? "custom", name: current ? feedstockAr(current.name) : "وقود مخصص", group: "", reference: "",
    ultimateDry: { C: n("C"), H: n("H"), O: n("O"), N: n("N"), S: n("S"), ash: n("ash") },
    proximateDry: { VM: n("VM"), FC: n("FC") }, moisturePct: n("MC"), hhvMJPerKgDry: n("HHV"),
  };
  return { feed, mc: feed.moisturePct! };
}

function readMass(mc: number): { kg: number; dryKg: number } {
  const kg = parseFloat($<HTMLInputElement>("mass").value);
  if (!Number.isFinite(kg) || kg <= 0) throw new Error("أدخل الكمية بالكيلوغرام");
  return { kg, dryKg: kg * (1 - mc / 100) };
}
function showDry() {
  const mc = parseFloat(fin("MC").value), kg = parseFloat($<HTMLInputElement>("mass").value);
  $("mass-dry").textContent = Number.isFinite(mc) && Number.isFinite(kg)
    ? `= ${fmt(kg * (1 - mc / 100), 0)} كغ جاف بعد طرح الرطوبة (${fmt(mc, 1)}٪)` : "";
}
$("mass").addEventListener("input", showDry);
$("fuel-fields").addEventListener("input", showDry);
feedSel.addEventListener("change", showDry);
showDry();

$("form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("form-err").textContent = "";
  const box = $("results");
  try {
    const { feed, mc } = readFeed();
    const { kg, dryKg } = readMass(mc);
    const [runP, metaP, runY, metaY] = await ready;
    if (proc === "gas") {
      const T_C = parseFloat($<HTMLInputElement>("T").value), SR = parseFloat($<HTMLInputElement>("ER").value), SBR = parseFloat($<HTMLInputElement>("SBR").value) || 0;
      if (!Number.isFinite(T_C) || !Number.isFinite(SR)) throw new Error("أدخل الحرارة و ER");
      if (SR <= 0) {
        box.innerHTML = `<h2>لا نعطي رقمًا هنا</h2><p class="note">التغويز بالبخار فقط (بدون هواء أو أكسجين): اختبرنا 100 تجربة من 17 بحثًا، وعلى أبحاث لم يرها الموديل لم يتوقع H₂ ولا CO₂ ولا CH₄ أفضل من المتوسط.</p>`;
        return;
      }
      const reactor = $<HTMLSelectElement>("reactor").value as "fluidized" | "downdraft" | "other";
      const p = await predictProducts(runP, metaP, feed, { T_K: T_C + 273.15, SR, SBR, reactor }, mc);
      const rel = metaP.reliability;
      const ext = examStats;
      const fuelKWh = feed.hhvMJPerKgDry / 3.6; // chemical energy of 1 kg dry fuel (HHV), kWh
      const capped = p.gasKWhPerKg.high > fuelKWh;
      const kwh: Range = { low: Math.min(p.gasKWhPerKg.low, fuelKWh), likely: Math.min(p.gasKWhPerKg.likely, fuelKWh), high: Math.min(p.gasKWhPerKg.high, fuelKWh) };
      box.innerHTML = `
        <div class="res-head"><h2>تركيب الغاز المتوقع</h2><span class="conf">مستوى الثقة: مدى ~80٪</span></div>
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
        <h3 class="total-h">لكميتك: ${fmt(kg, 0)} كغ كما هي = ${fmt(dryKg, 0)} كغ جاف</h3>
        <div class="energy total">
          <div><span>الغاز الكلي</span><b>${fmt(p.gasNm3PerKg.low * dryKg, 0)} – <em>${fmt(p.gasNm3PerKg.likely * dryKg, 0)}</em> – ${fmt(p.gasNm3PerKg.high * dryKg, 0)}</b><small>Nm³</small></div>
          <div><span>الطاقة الكلية في الغاز</span><b>${fmt(kwh.low * dryKg, 0)} – <em>${fmt(kwh.likely * dryKg, 0)}</em> – ${fmt(kwh.high * dryKg, 0)}</b><small>kWh (طاقة كيميائية قبل كفاءة المحرك أو المولّد)</small></div>
        </div>
        ${capped ? `<p class="note warn">طاقة الغاز المتوقعة تجاوزت طاقة الوقود نفسه (${fmt(fuelKWh, 2)} kWh/kg) فحُدّت بها؛ هذه الظروف تحتاج حرارة خارجية.</p>` : ""}
        ${p.reactorNoteAr ? `<p class="note">${p.reactorNoteAr}.</p>` : ""}
        ${p.noteAr ? `<p class="note">${p.noteAr}.</p>` : ""}
        ${p.outOfRange.length ? `<div class="note warn"><b>خارج نطاق بيانات التدريب (ثق بالنتيجة أقل):</b><ul>${p.outOfRange.map((s) => `<li>${arRange(s)}</li>`).join("")}</ul></div>` : `<p class="note ok">كل المدخلات داخل نطاق بيانات التدريب.</p>`}`;
    } else {
      const num = (id: string) => { const v = parseFloat($<HTMLInputElement>(id).value); return Number.isFinite(v) ? v : undefined; };
      const T_C = num("PT");
      if (T_C == null) throw new Error("أدخل حرارة الانحلال");
      // same basis as the app (lib/processor.ts): yields are % of the feed mass as found
      const p = await predictPyrolysis(runY, metaY, feed, { T_C, heatingRateCPerMin: num("PHR"), residenceTimeMin: num("PRT"), particleSizeMm: num("PPS") }, mc, { low: kg, likely: kg, high: kg });
      const kgOf = (r: Range) => `${fmt((r.low * kg) / 100, 0)} – <em>${fmt((r.likely * kg) / 100, 0)}</em> – ${fmt((r.high * kg) / 100, 0)}`;
      const row = (ar: string, r: Range, ok: boolean) => `<div class="gas">
        <div class="gas-top"><b>${ar}</b>${chip(ok, "مثبت أفضل من المتوسط", "تقدير تقريبي")}</div>${bar(r, 100)}
        <div class="nums"><span>منخفض <b>${fmt(r.low)}</b></span><span>مرجّح <b>${fmt(r.likely)}</b></span><span>مرتفع <b>${fmt(r.high)}</b></span><span class="u">٪ من وزن الوقود</span></div></div>`;
      box.innerHTML = `
        <div class="res-head"><h2>نواتج الانحلال الحراري</h2><span class="conf">مستوى الثقة: مدى ~80٪</span></div>
        ${row("فحم حيوي", p.biochar, true)}${row("زيت حيوي", p.bioOil, false)}
        <div class="energy"><div><span>غاز (بالفرق)</span><b>${fmt(p.gasByDifference)}</b><small>٪ = 100 − الفحم − الزيت</small></div></div>
        <h3 class="total-h">لكميتك: ${fmt(kg, 0)} كغ</h3>
        <div class="energy total">
          <div><span>فحم حيوي</span><b>${kgOf(p.biochar)}</b><small>كغ</small></div>
          <div><span>زيت حيوي</span><b>${kgOf(p.bioOil)}</b><small>كغ</small></div>
        </div>
        ${p.notesAr.map((n) => `<p class="note">${n}.</p>`).join("")}
        ${p.outOfRange.length ? `<div class="note warn"><b>خارج نطاق بيانات التدريب:</b><ul>${p.outOfRange.map((s) => `<li>${arRange(s)}</li>`).join("")}</ul></div>` : ""}`;
    }
  } catch (err) {
    $("form-err").textContent = err instanceof Error ? err.message : String(err);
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
    studies.map((s) => `<option value="${s}">${s} (${ex.runs.filter((r) => r.study === s).length})</option>`).join("");
  const draw = () => {
    $("runs").innerHTML = ex.runs.map((r, i) => ({ r, i })).filter(({ r }) => !sel.value || r.study === sel.value).map(({ r, i }) => `
      <div class="run">
        <div class="run-head"><b>${r.study}</b><span>${feedstockAr(r.feedstock)}</span><span class="rtype">${r.reactor === "downdraft" ? "سفلي السحب" : "طبقة مميعة"}</span>
          <span class="cond">${fmt(r.T_C, 0)}°C · ER ${fmt(r.ER, 2)} · بخار ${fmt(r.SBR, 2)}</span></div>
        <div class="run-gases">${TARGETS.filter((t) => r.measured[t.k] != null).map((t) => {
          const p = pred(i, t.out), y = r.measured[t.k]!;
          const inside = y >= p.low && y <= p.high;
          return `<div class="mini"><div class="mini-top"><span>${t.ar}</span><span class="${inside ? "in" : "out"}">حقيقي ${fmt(y, t.d)} · توقع من ${fmt(p.low, t.d)} إلى ${fmt(p.high, t.d)}</span></div>${bar(p, t.max, y)}</div>`;
        }).join("")}</div>
        ${r.flags ? `<div class="flags">ملاحظة التحويل: ${r.flags}</div>` : ""}
      </div>`).join("");
  };
  sel.onchange = draw;
  draw();
}
exam().catch((e) => ($("scores").innerHTML = `<div class="empty err">تعذّر تشغيل الامتحان: ${e.message ?? e}</div>`));

/* ---------------- tabs ---------------- */
document.querySelectorAll<HTMLButtonElement>(".tab").forEach((b) =>
  b.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((x) => x.classList.toggle("active", x === b));
    $("tab-try").classList.toggle("hidden", b.dataset.tab !== "try");
    $("tab-exam").classList.toggle("hidden", b.dataset.tab !== "exam");
  }));
