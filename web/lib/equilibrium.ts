/**
 * Stoichiometric equilibrium model of biomass gasification at a given temperature.
 *
 * Species: H2, CO, CO2, CH4, H2O (+ N2 inert). Two reactions fix the split:
 *   water-gas shift   CO + H2O ⇌ CO2 + H2
 *   steam reforming   CH4 + H2O ⇌ CO + 3 H2
 * plus C, H and O balances.
 *
 * Assumptions, keep them visible in the app:
 * - Temperature is given (no energy balance).
 * - A fraction `carbonConversion` of fuel carbon ends up in the gas (default 1 = no char or tar).
 * - Sulfur and fuel nitrogen chemistry is ignored; N2 from air passes through.
 * - Equilibrium is a thermodynamic limit. Real gasifiers usually give less H2 and
 *   more CH4 than this, so show it as "theoretical", not as a measured value.
 *
 * Checked against the 30 oxygen-steam experiments of Gil et al. (2022), Zenodo
 * 7358117 (scripts/check-physics.ts), with carbon conversion taken from each
 * experiment (0.44–1.05, median 0.75): H2 +22 points too high, CO −11, CO2 −1,
 * CH4 −9 (equilibrium gives ~0 CH4 at 1173 K, experiments 7–12 %), gas yield
 * +0.5 Nm³/kg. Use it as a ceiling; the measured-data model (products.onnx) is the
 * realistic estimate.
 *
 * Thermodynamic data: NIST Chemistry WebBook, gas-phase Shomate equations and
 * ΔfH°, S° from Chase (1998), NIST-JANAF Thermochemical Tables 4th ed.
 *   H2  https://webbook.nist.gov/cgi/cbook.cgi?ID=C1333740&Mask=1
 *   CO  https://webbook.nist.gov/cgi/cbook.cgi?ID=C630080&Mask=1
 *   CO2 https://webbook.nist.gov/cgi/cbook.cgi?ID=C124389&Mask=1
 *   CH4 https://webbook.nist.gov/cgi/cbook.cgi?ID=C74828&Mask=1
 *   H2O https://webbook.nist.gov/cgi/cbook.cgi?ID=C7732185&Mask=1
 */

import type { UltimateDry } from "./hhv";

type Shomate = { Tmin: number; Tmax: number; c: [number, number, number, number, number, number, number, number] };
//                                                       A       B       C       D       E       F       G       H

const SHOMATE: Record<"H2" | "CO" | "CO2" | "CH4" | "H2O", Shomate[]> = {
  H2: [
    { Tmin: 298, Tmax: 1000, c: [33.066178, -11.363417, 11.432816, -2.772874, -0.158558, -9.980797, 172.707974, 0.0] },
    { Tmin: 1000, Tmax: 2500, c: [18.563083, 12.257357, -2.859786, 0.268238, 1.97799, -1.147438, 156.288133, 0.0] },
    { Tmin: 2500, Tmax: 6000, c: [43.41356, -4.293079, 1.272428, -0.096876, -20.533862, -38.515158, 162.081354, 0.0] },
  ],
  CO: [
    { Tmin: 298, Tmax: 1300, c: [25.56759, 6.09613, 4.054656, -2.671301, 0.131021, -118.0089, 227.3665, -110.5271] },
    { Tmin: 1300, Tmax: 6000, c: [35.1507, 1.300095, -0.205921, 0.01355, -3.28278, -127.8375, 231.712, -110.5271] },
  ],
  CO2: [
    { Tmin: 298, Tmax: 1200, c: [24.99735, 55.18696, -33.69137, 7.948387, -0.136638, -403.6075, 228.2431, -393.5224] },
    { Tmin: 1200, Tmax: 6000, c: [58.16639, 2.720074, -0.492289, 0.038844, -6.447293, -425.9186, 263.6125, -393.5224] },
  ],
  CH4: [
    { Tmin: 298, Tmax: 1300, c: [-0.703029, 108.4773, -42.52157, 5.862788, 0.678565, -76.84376, 158.7163, -74.8731] },
    { Tmin: 1300, Tmax: 6000, c: [85.81217, 11.26467, -2.114146, 0.13819, -26.42221, -153.5327, 224.4143, -74.8731] },
  ],
  H2O: [
    { Tmin: 500, Tmax: 1700, c: [30.092, 6.832514, 6.793435, -2.53448, 0.082139, -250.881, 223.3967, -241.8264] },
    { Tmin: 1700, Tmax: 6000, c: [41.96426, 8.622053, -1.49978, 0.098119, -11.15764, -272.1797, 219.7809, -241.8264] },
  ],
};

export const VALID_T_K: [number, number] = [500, 2500];

function range(sp: keyof typeof SHOMATE, T: number): Shomate {
  const r = SHOMATE[sp].find((s) => T >= s.Tmin && T <= s.Tmax);
  if (!r) throw new Error(`${sp}: no Shomate data at ${T} K`);
  return r;
}

/** Absolute enthalpy ΔfH°298 + (H°T − H°298), kJ/mol. Shomate: H − H298 = … + F − H. */
export function enthalpy(sp: keyof typeof SHOMATE, T: number): number {
  const [A, B, C, D, E, F] = range(sp, T).c;
  const t = T / 1000;
  return A * t + (B * t ** 2) / 2 + (C * t ** 3) / 3 + (D * t ** 4) / 4 - E / t + F;
}

/** Standard entropy at 1 bar, J/(mol K). */
export function entropy(sp: keyof typeof SHOMATE, T: number): number {
  const [A, B, C, D, E, , G] = range(sp, T).c;
  const t = T / 1000;
  return A * Math.log(t) + B * t + (C * t ** 2) / 2 + (D * t ** 3) / 3 - E / (2 * t ** 2) + G;
}

/** Gibbs energy H − TS, kJ/mol (same reference as enthalpy). */
function gibbs(sp: keyof typeof SHOMATE, T: number): number {
  return enthalpy(sp, T) - (T * entropy(sp, T)) / 1000;
}

const R = 8.314462618e-3; // kJ/(mol K), CODATA 2018 exact value

/** ln K of the water-gas shift CO + H2O ⇌ CO2 + H2. */
export function lnKShift(T: number): number {
  const dG = gibbs("CO2", T) + gibbs("H2", T) - gibbs("CO", T) - gibbs("H2O", T);
  return -dG / (R * T);
}

/** ln K of steam reforming CH4 + H2O ⇌ CO + 3 H2 (pressures in bar). */
export function lnKReforming(T: number): number {
  const dG = gibbs("CO", T) + 3 * gibbs("H2", T) - gibbs("CH4", T) - gibbs("H2O", T);
  return -dG / (R * T);
}

// Molar masses, g/mol, IUPAC standard atomic weights.
const MW = { C: 12.011, H: 1.008, O: 15.999, N: 14.007 };
const MW_H2O = 2 * MW.H + MW.O;
const MW_O2 = 2 * MW.O;
const MW_N2 = 2 * MW.N;

/** m³ per mol of ideal gas at 0 °C and 1 atm (normal m³), from R·T/P. */
export const NORMAL_M3_PER_MOL = (8.314462618 * 273.15) / 101325;

/** Lower heating values of the fuel gases at 25 °C, kJ/mol, from the same ΔfH° (water as vapour). */
const DHF = { CO: -110.53, CO2: -393.52, CH4: -74.87, H2O: -241.83 }; // Chase 1998 via NIST
export const GAS_LHV_KJ_PER_MOL = {
  H2: -DHF.H2O,
  CO: DHF.CO - DHF.CO2,
  CH4: DHF.CH4 - DHF.CO2 - 2 * DHF.H2O,
};

export interface GasifierInput {
  fuel: UltimateDry;
  /** fuel moisture, wt % of wet fuel */
  moisturePct: number;
  /** gasifier temperature, K */
  T: number;
  /** pressure, bar (default 1.01325) */
  P?: number;
  /** kg pure O2 per kg dry fuel */
  o2PerKg?: number;
  /** kg air per kg dry fuel (O2 and N2 by the standard dry-air mole fractions below) */
  airPerKg?: number;
  /** kg steam per kg dry fuel */
  steamPerKg?: number;
  /** fraction of fuel carbon gasified, 0..1 (default 1) */
  carbonConversion?: number;
}

/**
 * Dry air composition by mole: O2 0.20946, the rest treated as N2 (Ar lumped in).
 * Source: U.S. Standard Atmosphere 1976 (O2 20.946 %).
 */
const AIR_O2_MOLE_FRACTION = 0.20946;

export interface GasifierResult {
  /** mol per kg dry fuel */
  moles: { H2: number; CO: number; CO2: number; CH4: number; H2O: number; N2: number };
  /** dry gas, vol % (= mol %) */
  dryVolPct: { H2: number; CO: number; CO2: number; CH4: number; N2: number };
  /** dry gas, normal m³ per kg dry fuel */
  dryGasNm3PerKg: number;
  /** chemical energy in the gas (LHV), MJ per kg dry fuel */
  gasLhvMJPerKg: number;
  /** gas LHV, MJ per normal m³ of dry gas */
  gasLhvMJPerNm3: number;
}

/** Stoichiometric O2 for complete combustion, kg O2 per kg dry fuel. */
export function stoichO2PerKg(f: UltimateDry): number {
  const nC = (f.C * 10) / MW.C;
  const nH = (f.H * 10) / MW.H;
  const nO = (f.O * 10) / MW.O;
  const nS = (f.S * 10) / 32.06;
  const molO2 = nC + nH / 4 + nS - nO / 2;
  return (molO2 * MW_O2) / 1000;
}

export function equilibrium(inp: GasifierInput): GasifierResult {
  const { fuel, T } = inp;
  if (T < VALID_T_K[0] || T > VALID_T_K[1]) throw new Error(`T outside ${VALID_T_K.join("–")} K`);
  const P = inp.P ?? 1.01325;
  const cc = inp.carbonConversion ?? 1;
  const m = inp.moisturePct / 100;
  const waterPerKgDry = m / (1 - m) + (inp.steamPerKg ?? 0);

  const airMol = ((inp.airPerKg ?? 0) * 1000) / (AIR_O2_MOLE_FRACTION * MW_O2 + (1 - AIR_O2_MOLE_FRACTION) * MW_N2);
  const o2Mol = ((inp.o2PerKg ?? 0) * 1000) / MW_O2 + airMol * AIR_O2_MOLE_FRACTION;
  const n2Mol = airMol * (1 - AIR_O2_MOLE_FRACTION) + (fuel.N * 10) / MW_N2;
  const h2oMol = (waterPerKgDry * 1000) / MW_H2O;

  // element totals, mol per kg dry fuel
  const nC = ((fuel.C * 10) / MW.C) * cc;
  const nH = (fuel.H * 10) / MW.H + 2 * h2oMol;
  const nO = (fuel.O * 10) / MW.O + h2oMol + 2 * o2Mol;

  const lnK1 = lnKShift(T);
  const lnK2 = lnKReforming(T);

  // Unknowns: CH4 = x, CO = c. The rest follow from the element balances.
  const species = (x: number, c: number) => {
    const CO2 = nC - c - x;
    const H2O = nO - c - 2 * CO2;
    const H2 = (nH - 2 * H2O - 4 * x) / 2;
    return { CO: c, CO2, CH4: x, H2O, H2 };
  };
  const cBounds = (x: number): [number, number] => [
    Math.max(0, 2 * nC - 2 * x - nO),
    Math.min(nC - x, (nH - 2 * nO + 4 * nC - 8 * x) / 2),
  ];
  const bisect = (f: (v: number) => number, lo: number, hi: number) => {
    // f decreasing on (lo, hi)
    for (let i = 0; i < 200; i++) {
      const mid = (lo + hi) / 2;
      if (f(mid) > 0) lo = mid;
      else hi = mid;
    }
    return (lo + hi) / 2;
  };

  const solveCO = (x: number) => {
    const [lo, hi] = cBounds(x);
    if (!(lo < hi)) return NaN;
    return bisect((c) => {
      const s = species(x, c);
      return Math.log(s.CO2) + Math.log(s.H2) - Math.log(s.CO) - Math.log(s.H2O) - lnK1;
    }, lo, hi);
  };

  // largest CH4 for which a feasible CO exists
  let xHi = nC;
  {
    let lo = 0;
    let hi = nC;
    const [a, b] = cBounds(0);
    if (!(a < b)) throw new Error("No feasible gas: too much oxygen for gasification (this is combustion)");
    for (let i = 0; i < 200; i++) {
      const mid = (lo + hi) / 2;
      const [l, h] = cBounds(mid);
      if (l < h) lo = mid;
      else hi = mid;
    }
    xHi = lo;
  }

  const x = bisect((xv) => {
    const c = solveCO(xv);
    const s = species(xv, c);
    const ntot = s.H2 + s.CO + s.CO2 + s.CH4 + s.H2O + n2Mol;
    // K2 = (yCO yH2^3)/(yCH4 yH2O) (P/P0)^2, P0 = 1 bar
    const lhs = Math.log(s.CO) + 3 * Math.log(s.H2) - Math.log(s.CH4) - Math.log(s.H2O) + 2 * Math.log(P / ntot);
    return lhs - lnK2; // decreasing in CH4: more CH4 lowers the CO·H2³ / (CH4·H2O) ratio
  }, 1e-12, xHi * (1 - 1e-9));

  const s = species(x, solveCO(x));
  const dry = s.H2 + s.CO + s.CO2 + s.CH4 + n2Mol;
  const pct = (v: number) => (100 * v) / dry;
  const lhvKJ = s.H2 * GAS_LHV_KJ_PER_MOL.H2 + s.CO * GAS_LHV_KJ_PER_MOL.CO + s.CH4 * GAS_LHV_KJ_PER_MOL.CH4;
  const nm3 = dry * NORMAL_M3_PER_MOL;
  return {
    moles: { ...s, N2: n2Mol },
    dryVolPct: { H2: pct(s.H2), CO: pct(s.CO), CO2: pct(s.CO2), CH4: pct(s.CH4), N2: pct(n2Mol) },
    dryGasNm3PerKg: nm3,
    gasLhvMJPerKg: lhvKJ / 1000,
    gasLhvMJPerNm3: lhvKJ / 1000 / nm3,
  };
}
