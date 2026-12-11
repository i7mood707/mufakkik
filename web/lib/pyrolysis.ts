/**
 * Pyrolysis products from the measured-data model (public/models/pyrolysis.onnx).
 *
 * Trained on ~1,670 experiments from 121 published papers (Abaei & Tavakoli 2024,
 * Zenodo 13645157, CC BY 4.0). Scored on papers it never saw (ml/train_pyrolysis.py):
 *   biochar: error 6.0 points vs 8.7 for the data average (R² 0.49) -> useful
 *   bio-oil: error 9.9 vs 10.0 (R² 0.02) -> no better than the average; bio-oil depends
 *            on each rig's condensers, which are not inputs. Show its range only.
 * Gas is not modelled: shown as 100 − biochar − bio-oil, "by difference".
 * Unknown inputs (e.g. heating rate) can be left out: the model accepts NaN.
 */

import type { MeasuredFeedstock, Range } from "./feedstock";
import type { RunModel } from "./products";

export interface PyrolysisMeta {
  input: { name: string; order: string[] };
  valid_ranges: Record<string, [number, number]>;
  source: string;
}

export interface PyrolysisConditions {
  T_C: number;
  heatingRateCPerMin?: number;
  residenceTimeMin?: number;
  particleSizeMm?: number;
}

export interface PyrolysisResult {
  /** wt % of feed */
  biochar: Range;
  bioOil: Range;
  /** 100 − biochar − bio-oil at the likely values, clipped to 0..100 */
  gasByDifference: number;
  /** kg, for a feed mass range */
  biocharKg?: Range;
  outOfRange: string[];
  notesAr: string[];
  source: string;
}

export async function predictPyrolysis(
  run: RunModel, meta: PyrolysisMeta, f: MeasuredFeedstock, c: PyrolysisConditions, moisturePct: number, feedKg?: Range,
): Promise<PyrolysisResult> {
  const v: Record<string, number> = {
    T_C: c.T_C,
    heating_rate_C_per_min: c.heatingRateCPerMin ?? NaN,
    residence_time_min: c.residenceTimeMin ?? NaN,
    particle_size_mm: c.particleSizeMm ?? NaN,
    moisture_pct: moisturePct,
    C_pct: f.ultimateDry.C, H_pct: f.ultimateDry.H, N_pct: f.ultimateDry.N, ash_pct: f.ultimateDry.ash,
    VM_pct: f.proximateDry.VM, FC_pct: f.proximateDry.FC,
  };
  const order = meta.input.order;
  const row = order.map((k) => {
    if (!(k in v)) throw new Error(`pyrolysis model wants unknown feature ${k}`);
    return v[k];
  });
  const outOfRange = order.flatMap((k, i) => {
    const [lo, hi] = meta.valid_ranges[k];
    return Number.isFinite(row[i]) && (row[i] < lo || row[i] > hi) ? [`${k} ${row[i]} (data ${lo}–${hi})`] : [];
  });
  const out = await run(meta.input.name, Float32Array.from(row), 1, order.length);
  const r = (k: string): Range => ({ low: out[k][0], likely: out[k][1], high: Math.min(out[k][2], 100) });
  const biochar = r("biochar_wt_pct");
  const bioOil = r("bio_oil_wt_pct");
  const res: PyrolysisResult = {
    biochar,
    bioOil,
    gasByDifference: Math.min(100, Math.max(0, 100 - biochar.likely - bioOil.likely)),
    outOfRange,
    notesAr: [
      "نسبة الزيت الحيوي تعتمد كثيرًا على جهاز المعالج (المكثفات)، وفي الاختبار على أبحاث لم يرها النموذج لم يكن أدق من المتوسط، فاعتمد على المدى لا الرقم الوسطي",
      "الغاز محسوب بالفرق: 100 − الفحم − الزيت",
    ],
    source: meta.source,
  };
  if (feedKg) {
    const k = (p: number) => p / 100;
    res.biocharKg = { low: feedKg.low * k(biochar.low), likely: feedKg.likely * k(biochar.likely), high: feedKg.high * k(biochar.high) };
  }
  return res;
}
