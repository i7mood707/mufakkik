/**
 * Gasification products from the measured-data model (public/models/products.onnx).
 *
 * Model: XGBoost q10/q50/q90 widened by conformal calibration to ~80 % coverage,
 * trained on 30 oxygen-steam experiments, 10 biomasses (Gil et al. 2022, Zenodo
 * 7358117, CC BY 4.0). See ml/train_products.py and public/models/products.json.
 * On a biomass it has not seen it is only a little better than the data average,
 * so always show the range and the out-of-range warnings.
 *
 * Column meaning, checked against all 30 rows of the dataset:
 *   SR  = O2 supplied / stoichiometric O2
 *   SBR = kg steam per kg biomass
 *   SA  = mol steam / mol "equivalent air", equivalent air = mol O2 / 0.20946 (within ±4 %)
 *
 * This file does not import onnxruntime-web: the page passes a `run` function, so
 * the same code works in the browser and in Node tests.
 */

import { stoichO2PerKg, GAS_LHV_KJ_PER_MOL, NORMAL_M3_PER_MOL } from "./equilibrium";
import type { MeasuredFeedstock, Range } from "./feedstock";

export interface ProductsMeta {
  input: { name: string; order: string[] };
  outputs: Record<string, { columns: string[]; unit: string }>;
  valid_ranges: Record<string, [number, number]>;
  valid_ranges_gas_yield?: Record<string, [number, number]>;
  /** per output: better than predicting the average (bootstrap 95% CI), or not proven */
  reliability?: Record<string, "better_than_average" | "not_proven">;
  /** extra margin added to both ends of a gas range that was too narrow on gasifiers never seen in training
   *  (ml/recalibrate_new_rig.py: CO2 was inside its range 40 % of the time on 10 new rigs, 86 % with the margin
   *  when each rig is held out of the calibration) */
  extra_margin_new_rig?: Record<string, number>;
  /** per gasifier type: shift added to low, likely and high of a gas (ml/reactor_offset.py; training data are all
   *  fluidized bed, and on 4 downdraft rigs never seen in training the model was ~5 points low on CO) */
  reactor_offset?: Record<string, Record<string, number>>;
  source: string;
}

/** Runs the ONNX model: features [n × F] float32 → output name → [n × 3] (low, likely, high). */
export type RunModel = (inputName: string, features: Float32Array, rows: number, cols: number) => Promise<Record<string, Float32Array>>;

export interface GasifierConditions {
  T_K: number;
  /** O2 supplied / stoichiometric O2 */
  SR: number;
  /** kg steam per kg biomass */
  SBR: number;
  /** gasifier type; the training data are all fluidized bed. Unknown/other = no correction, with a note */
  reactor?: "fluidized" | "downdraft" | "other";
}

export interface ProductsResult {
  volPct: { H2: Range; CO: Range; CO2: Range; CH4: Range };
  gasNm3PerKg: Range;
  /** energy in the gas per kg biomass, kWh (from likely composition × yield range) */
  gasKWhPerKg: Range;
  /** inputs outside the training data, e.g. "T_K 1300 (data 973–1173)" */
  outOfRange: string[];
  /** model inputs outside the training data (feature names), for filtering searches */
  outOfRangeKeys: string[];
  /** true when the gas-yield output is outside the runs where gas yield was measured */
  gasYieldOutOfRange: boolean;
  /** outputs that were NOT shown to beat a plain average in testing (show them as rough) */
  notProven: string[];
  /** Arabic note for the UI, empty if all outputs are proven */
  noteAr: string;
  /** Arabic note about the gasifier type, empty for fluidized bed */
  reactorNoteAr: string;
  source: string;
}

const AIR_O2 = 0.20946;
const M_H2O = 18.015;

/** Element balance per mole of fuel carbon, from the inputs only. SAME formulas as ml/physics_features.py
 *  (checked by scripts/check-physics-features.ts). */
export function physicsFeatures(u: MeasuredFeedstock["ultimateDry"], c: GasifierConditions, moisturePct: number) {
  const nC = (u.C * 10) / 12.011, nH = (u.H * 10) / 1.008, nO = (u.O * 10) / 15.999;
  const stoich = nC + nH / 4 + ((u.S ?? 0) * 10) / 32.06 - nO / 2; // mol O2 per kg dry fuel
  const o2 = c.SR * stoich;
  const mc = moisturePct;
  const h2o = ((c.SBR * 1000) / M_H2O) * (100 / (100 - mc)) + (mc / (100 - mc)) * (1000 / M_H2O);
  return {
    HC_fuel: nH / nC, OC_fuel: nO / nC, O2agent_per_C: o2 / nC, H2O_per_C: h2o / nC,
    O_total_per_C: (nO + 2 * o2 + h2o) / nC, H_total_per_C: (nH + 2 * h2o) / nC,
  };
}

export function featureRow(f: MeasuredFeedstock, c: GasifierConditions, moisturePct: number, order: string[]): number[] {
  const u = f.ultimateDry;
  const o2Mol = (c.SR * stoichO2PerKg(u) * 1000) / 32;
  // air gasification without steam: SBR = 0 -> SA = 0 (as in the literature rows of the training data)
  // no O2 at all (steam only): SA is undefined -> NaN (the model treats it as missing), never Infinity
  const SA = c.SBR === 0 ? 0 : o2Mol > 0 ? ((c.SBR * 1000) / M_H2O) / (o2Mol / AIR_O2) : NaN;
  const v: Record<string, number> = {
    C_pct: u.C, H_pct: u.H, N_pct: u.N, S_pct: u.S, O_pct: u.O, ash_pct: u.ash,
    VM_pct: f.proximateDry.VM, FC_pct: f.proximateDry.FC, MC_pct: moisturePct,
    HHV_MJ_per_kg: f.hhvMJPerKgDry, T_K: c.T_K, SR: c.SR, SA, SBR: c.SBR,
    ...physicsFeatures(u, c, moisturePct),
  };
  return order.map((k) => {
    if (!(k in v)) throw new Error(`products model wants unknown feature ${k}`);
    return v[k];
  });
}

export async function predictProducts(
  run: RunModel, meta: ProductsMeta, feed: MeasuredFeedstock, cond: GasifierConditions, moisturePct: number,
): Promise<ProductsResult> {
  return (await predictProductsBatch(run, meta, feed, [cond], moisturePct))[0];
}

/** Same as predictProducts for many conditions at once (one model call), e.g. to search for the best settings. */
export async function predictProductsBatch(
  run: RunModel, meta: ProductsMeta, feed: MeasuredFeedstock, conds: GasifierConditions[], moisturePct: number,
): Promise<ProductsResult[]> {
  const order = meta.input.order;
  const rows = conds.map((c) => featureRow(feed, c, moisturePct, order));
  const out = await run(meta.input.name, Float32Array.from(rows.flat()), rows.length, order.length);
  return rows.map((row, i) => resultFor(meta, order, row, conds[i], (k) => [out[k][3 * i], out[k][3 * i + 1], out[k][3 * i + 2]]));
}

function resultFor(meta: ProductsMeta, order: string[], row: number[], cond: GasifierConditions, raw: (k: string) => number[]): ProductsResult {
  const outOfRangeKeys = order.filter((k, i) => {
    const [lo, hi] = meta.valid_ranges[k];
    return row[i] < lo || row[i] > hi;
  });
  const outOfRange = outOfRangeKeys.map((k) => {
    const i = order.indexOf(k), [lo, hi] = meta.valid_ranges[k];
    return `${k} ${+row[i].toFixed(3)} (data ${lo}–${hi})`;
  });
  // gas yield is known for fewer runs (Gil O2-steam + Milcak air/air-steam/O2-steam), so it has its own ranges
  const yr = meta.valid_ranges_gas_yield;
  const yOut = yr ? order.filter((k, i) => yr[k] && (row[i] < yr[k][0] || row[i] > yr[k][1])) : [];
  if (yOut.length) outOfRange.push(`gas yield: ${yOut.join(", ")} outside the runs where gas yield was measured`);
  const shift = meta.reactor_offset?.[cond.reactor ?? "fluidized"] ?? {};
  const r = (k: string): Range => {
    const [lo, mid, hi] = raw(k);
    const m = meta.extra_margin_new_rig?.[k] ?? 0, d = shift[k] ?? 0;
    if (!m && !d) return { low: lo, likely: mid, high: hi };
    return { low: Math.max(0, lo - m + d), likely: Math.max(0, mid + d), high: hi + m + d };
  };
  const volPct = { H2: r("H2_vol_pct"), CO: r("CO_vol_pct"), CO2: r("CO2_vol_pct"), CH4: r("CH4_vol_pct") };
  // In the data H2 + CO + CO2 + CH4 = 100 (N2-free dry gas). The four outputs are separate
  // models, so rescale the likely values to sum to 100; low/high stay as predicted.
  const sum = volPct.H2.likely + volPct.CO.likely + volPct.CO2.likely + volPct.CH4.likely;
  if (sum > 0)
    for (const k of ["H2", "CO", "CO2", "CH4"] as const) {
      const v = volPct[k];
      v.likely = Math.min(v.high, Math.max(v.low, (v.likely * 100) / sum));
    }
  const gas = r("gas_yield_m3_per_kg");
  // LHV of the gas at the likely composition, kJ per normal m³ (GAS assumed in normal m³)
  const kJPerNm3 =
    (volPct.H2.likely * GAS_LHV_KJ_PER_MOL.H2 + volPct.CO.likely * GAS_LHV_KJ_PER_MOL.CO + volPct.CH4.likely * GAS_LHV_KJ_PER_MOL.CH4) /
    100 / NORMAL_M3_PER_MOL;
  const kWh = (m3: number) => (m3 * kJPerNm3) / 3600;
  const label: Record<string, string> = { H2_vol_pct: "H2", CO_vol_pct: "CO", CO2_vol_pct: "CO2", CH4_vol_pct: "CH4", gas_yield_m3_per_kg: "كمية الغاز" };
  const notProven = Object.entries(meta.reliability ?? {}).filter(([, v]) => v === "not_proven").map(([k]) => label[k] ?? k);
  return {
    volPct,
    gasNm3PerKg: gas,
    gasKWhPerKg: { low: kWh(gas.low), likely: kWh(gas.likely), high: kWh(gas.high) },
    outOfRange,
    outOfRangeKeys,
    gasYieldOutOfRange: yOut.length > 0,
    notProven,
    noteAr: notProven.length
      ? `تقدير تقريبي: ${notProven.join("، ")} لم يثبت في الاختبار أنها أدق من المتوسط، اعتمد على المدى لا الرقم الوسطي` +
        // ml/external_test.py: on 7 runs from a rig never seen in training (Pio 2023, eucalyptus, 800 C) every
        // measured gas yield was BELOW the low bound (that rig converted ~67 % of the carbon to gas).
        (meta.reliability?.gas_yield_m3_per_kg === "not_proven"
          ? ". كمية الغاز تعتمد كثيرًا على جهازك (كم من الكربون يتحول لغاز)، وفي اختبار على جهاز لم يره النموذج كانت الكمية الفعلية أقل من المدى، فاعتبر الحد الأدنى سقفًا متفائلًا حتى تقيس جهازك"
          : "")
      : "",
    reactorNoteAr:
      cond.reactor === "downdraft"
        ? `مغوّز سفلي السحب: كل بيانات التدريب من الطبقة المميعة، وفي 4 مغوّزات سفلية لم يرها الموديل كان CO أعلى من توقعه بحوالي ${fmt1(shift.CO_vol_pct ?? 0)} نقاط في كل واحد منها، فأُضيفت هذه القيمة. باقي الغازات لم يثبت أن تصحيحها يفيد فتُركت كما هي`
        : cond.reactor === "other"
          ? "نوع المغوّز غير معروف أو مختلف (مثل الصاعد): الموديل تدرّب على الطبقة المميعة فقط، فاعتبر النتيجة تقريبية أكثر"
          : "",
    source: meta.source,
  };
}
const fmt1 = (v: number) => v.toFixed(1);
