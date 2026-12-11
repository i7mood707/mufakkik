/**
 * Heating value of a solid fuel from its ultimate analysis.
 *
 * HHV: Channiwala & Parikh (2002), "A unified correlation for estimating HHV of
 * solid, liquid and gaseous fuels", Fuel 81(8):1051–1063,
 * doi:10.1016/S0016-2361(01)00131-4. Check the paper for its validity range.
 *
 * LHV: removes the condensation heat of the water formed from fuel hydrogen and of
 * the fuel moisture. Latent heat at 25 °C from CODATA (Cox, Wagman & Medvedev 1984)
 * formation enthalpies of liquid and gaseous water.
 */

/** Ultimate analysis, dry basis, wt %. C + H + O + N + S + ash should be about 100. */
export interface UltimateDry {
  C: number;
  H: number;
  O: number;
  N: number;
  S: number;
  ash: number;
}

/** kJ/mol, CODATA: ΔfH°(H2O, liquid) and ΔfH°(H2O, gas). */
const DHF_WATER_LIQUID = -285.83;
const DHF_WATER_GAS = -241.826;
/** g/mol, from IUPAC standard atomic weights (H 1.008, O 15.999). */
const M_H2O = 18.015;
const M_H2 = 2.016;

/** Latent heat of water at 25 °C, MJ/kg (= kJ/g). About 2.44. */
export const WATER_LATENT_HEAT_MJ_PER_KG = (DHF_WATER_GAS - DHF_WATER_LIQUID) / M_H2O;
/** kg of water formed per kg of fuel hydrogen. About 8.94. */
const WATER_PER_H = M_H2O / M_H2;

/** Higher heating value, MJ/kg dry fuel (Channiwala–Parikh). */
export function hhvDry(u: UltimateDry): number {
  return 0.3491 * u.C + 1.1783 * u.H + 0.1005 * u.S - 0.1034 * u.O - 0.0151 * u.N - 0.0211 * u.ash;
}

/** Lower heating value, MJ/kg dry fuel. */
export function lhvDry(u: UltimateDry, hhv = hhvDry(u)): number {
  return hhv - WATER_LATENT_HEAT_MJ_PER_KG * WATER_PER_H * (u.H / 100);
}

/**
 * Lower heating value of the fuel as received, MJ/kg wet fuel.
 * @param moisturePct moisture, wt % of the wet fuel
 */
export function lhvWet(u: UltimateDry, moisturePct: number, hhv = hhvDry(u)): number {
  const m = moisturePct / 100;
  return lhvDry(u, hhv) * (1 - m) - WATER_LATENT_HEAT_MJ_PER_KG * m;
}

export const MJ_PER_KWH = 3.6;

/** Chemical energy in a mass of fuel, kWh. */
export function fuelEnergyKWh(massKg: number, lhvMJPerKg: number): number {
  return (massKg * lhvMJPerKg) / MJ_PER_KWH;
}
