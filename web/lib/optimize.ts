/**
 * "Best settings": the model is run on a grid of gasifier settings and the best one for the user's goal is picked.
 *
 * Honesty rules:
 *  - only settings inside the training data are searched (T, ER and steam ranges in products.json, and every
 *    setting-dependent feature must stay inside its training range), so the model is never asked to extrapolate;
 *  - a setting whose likely gas energy exceeds the fuel's own energy is dropped (it would need outside heat);
 *  - for the energy goal, settings inside the runs where gas yield was measured are preferred when any exist.
 * The answer is the model's best guess, not a guarantee: the user should test around it on their own gasifier.
 */
import type { MeasuredFeedstock } from "./feedstock";
import { predictProductsBatch, type GasifierConditions, type ProductsMeta, type ProductsResult, type RunModel } from "./products";

export type Goal = "energy" | "h2";

export interface Candidate { cond: GasifierConditions; result: ProductsResult; score: number }
export interface BestSettings {
  best: Candidate;
  /** next best settings that differ from the best one */
  alternatives: Candidate[];
  /** how many settings were tried, and how many were inside the training data */
  tried: number;
  valid: number;
  /** false when no searched setting was inside the runs where gas yield was measured */
  yieldInsideData: boolean;
}

/** features that change with the settings (fuel features cannot be changed by the operator) */
const SETTING_FEATURES = ["T_K", "SR", "SA", "SBR", "O2agent_per_C", "H2O_per_C", "O_total_per_C", "H_total_per_C"];

const steps = (lo: number, hi: number, step: number) => {
  const v: number[] = [];
  for (let x = lo; x <= hi + 1e-9; x += step) v.push(+x.toFixed(4));
  return v;
};

export async function bestGasifierSettings(
  run: RunModel, meta: ProductsMeta, feed: MeasuredFeedstock, moisturePct: number,
  opts: { reactor: GasifierConditions["reactor"]; steam: boolean; goal: Goal },
): Promise<BestSettings | null> {
  const [tLo, tHi] = meta.valid_ranges.T_K;
  const [srLo, srHi] = meta.valid_ranges.SR;
  const [, sbrHi] = meta.valid_ranges.SBR;
  // round °C steps (25 °C) inside the training range
  const Ts = steps(Math.ceil((tLo - 273.15) / 25) * 25, tHi - 273.15, 25).map((c) => c + 273.15).filter((k) => k >= tLo - 1e-6 && k <= tHi + 1e-6);
  const SRs = steps(Math.max(0.1, Math.ceil(srLo * 40) / 40), srHi, 0.025);
  const SBRs = opts.steam ? [0, 0.25, 0.5, 0.75, 1, 1.5, 2].filter((v) => v <= sbrHi) : [0];
  const conds: GasifierConditions[] = [];
  for (const T_K of Ts) for (const SR of SRs) for (const SBR of SBRs) conds.push({ T_K, SR, SBR, reactor: opts.reactor });

  const results = await predictProductsBatch(run, meta, feed, conds, moisturePct);
  const fuelKWhPerKg = feed.hhvMJPerKgDry / 3.6;
  let pool: Candidate[] = results
    .map((result, i) => ({ cond: conds[i], result, score: opts.goal === "energy" ? result.gasKWhPerKg.likely : result.volPct.H2.likely }))
    .filter((c) => !c.result.outOfRangeKeys.some((k) => SETTING_FEATURES.includes(k)))
    .filter((c) => c.result.gasKWhPerKg.likely <= fuelKWhPerKg);
  const valid = pool.length;
  if (!pool.length) return null;
  const inYield = pool.filter((c) => !c.result.gasYieldOutOfRange);
  const yieldInsideData = inYield.length > 0;
  if (opts.goal === "energy" && yieldInsideData) pool = inYield;
  pool.sort((a, b) => b.score - a.score);
  const best = pool[0];
  // alternatives: next best with a visibly different setting (≥ 50 K, ≥ 0.05 ER or another steam level)
  const alternatives: Candidate[] = [];
  for (const c of pool.slice(1)) {
    const differs = (x: Candidate) =>
      Math.abs(x.cond.T_K - c.cond.T_K) >= 50 || Math.abs(x.cond.SR - c.cond.SR) >= 0.05 || x.cond.SBR !== c.cond.SBR;
    if ([best, ...alternatives].every(differs)) alternatives.push(c);
    if (alternatives.length === 2) break;
  }
  return { best, alternatives, tried: conds.length, valid, yieldInsideData };
}
