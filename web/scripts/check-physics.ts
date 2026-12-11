// Run: node --import ./scripts/ts-resolve.mjs scripts/check-physics.ts   (from /web)
import { readFileSync } from "node:fs";
import { hhvDry } from "../lib/hhv";
import { equilibrium, stoichO2PerKg } from "../lib/equilibrium";
import { MEASURED, CATEGORIES, lhvRange } from "../lib/feedstock";
import { pileSize, pileMassKg, energyKWh, massFromTrees } from "../lib/quantity";
import { thermalWarnings } from "../lib/plastics";

const mean = (a: number[]) => a.reduce((s, v) => s + v, 0) / a.length;

// 1. Channiwala–Parikh vs measured HHV
const err = MEASURED.map((m) => hhvDry(m.ultimateDry) - m.hhvMJPerKgDry);
console.log(`HHV correlation vs measured, ${MEASURED.length} feedstocks: mean error ${mean(err).toFixed(2)}, mean |error| ${mean(err.map(Math.abs)).toFixed(2)} MJ/kg, worst ${Math.max(...err.map(Math.abs)).toFixed(2)}`);

// 2. Equilibrium vs the 30 Gil et al. experiments (O2 + steam, gas reported N2-free)
// Assumed column meaning: SR = O2 / stoichiometric O2, SBR = kg steam per kg biomass.
const csv = readFileSync(new URL("../../ml/data/gasification/data_GASIF_biomass.csv", import.meta.url), "utf8").trim().split(/\r?\n/);
const head = csv[0].split(",");
const rows = csv.slice(1).map((l) => Object.fromEntries(l.split(",").map((v, i) => [head[i], i ? +v : v])));
const keys = ["H2", "CO", "CO2", "CH4"] as const;
const col = { H2: "volH2 (%)", CO: "volCO (%)", CO2: "volCO2 (%)", CH4: "volCH4 (%)" };
const diffs: Record<string, number[]> = { H2: [], CO: [], CO2: [], CH4: [], yield: [] };
for (const r of rows) {
  const fuel = { C: r["C (%)"], H: r["H (%)"], O: r["O (%)"], N: r["N (%)"], S: r["S (%)"], ash: r["ash (%)"] };
  const res = equilibrium({ fuel, moisturePct: r["MC (%)"], T: r["T (K)"], o2PerKg: r["SR"] * stoichO2PerKg(fuel), steamPerKg: r["SBR"] });
  const fuelN2 = res.moles.N2;
  const sum = res.moles.H2 + res.moles.CO + res.moles.CO2 + res.moles.CH4;
  for (const k of keys) diffs[k].push((100 * res.moles[k]) / sum - r[col[k]]);
  diffs.yield.push(res.dryGasNm3PerKg * (sum / (sum + fuelN2)) - r["GAS (m3/kg biom)"]);
}
console.log("\nEquilibrium (T given, full carbon conversion) minus measured, 30 experiments:");
for (const [k, d] of Object.entries(diffs)) console.log(`  ${k.padEnd(6)} mean ${mean(d).toFixed(2).padStart(7)}   mean |diff| ${mean(d.map(Math.abs)).toFixed(2)}`);

// 3. Example: one experiment in full
const r0 = rows[0];
const f0 = { C: r0["C (%)"], H: r0["H (%)"], O: r0["O (%)"], N: r0["N (%)"], S: r0["S (%)"], ash: r0["ash (%)"] };
const e0 = equilibrium({ fuel: f0, moisturePct: r0["MC (%)"], T: r0["T (K)"], o2PerKg: r0["SR"] * stoichO2PerKg(f0), steamPerKg: r0["SBR"] });
console.log(`\nExample ${r0["BIOMASS"]} at ${r0["T (K)"]} K:`, Object.fromEntries(Object.entries(e0.dryVolPct).map(([k, v]) => [k, +v.toFixed(1)])),
  `gas ${e0.dryGasNm3PerKg.toFixed(2)} Nm3/kg, ${e0.gasLhvMJPerNm3.toFixed(1)} MJ/Nm3`);
console.log("  measured:", { H2: r0["volH2 (%)"], CO: r0["volCO (%)"], CO2: r0["volCO2 (%)"], CH4: r0["volCH4 (%)"] }, `gas ${r0["GAS (m3/kg biom)"]}`);

// 4. Categories
import { bulkDensity, hhvCheck } from "../lib/feedstock";
console.log("\nCategories (LHV as received, MJ/kg, from proxies; bulk density kg/m³):");
for (const c of CATEGORIES) {
  const r = lhvRange(c);
  const dens = c.bulkDensity.map((b) => `${b.form}: ${b.density.value ? `${b.density.value.low}/${b.density.value.likely}/${b.density.value.high}` : "TODO"}`).join(", ");
  console.log(`  ${c.label.padEnd(13)} LHV ${r ? `${r.low.toFixed(1)} / ${r.likely.toFixed(1)} / ${r.high.toFixed(1)}` : "needs moisture"}   ${dens}`);
}
for (const id of ["DP_PFB", "DP_PFM", "DP_PL"]) {
  const h = hhvCheck(MEASURED.find((m) => m.id === id)!);
  console.log(`  ${id}: measured HHV ${h.measured}, Channiwala–Parikh ${h.correlation.toFixed(2)} MJ/kg dry`);
}
const palm = CATEGORIES[0];
const lp = lhvRange(palm, 10)!; // 10 % = example user input, not data
console.log(`  palm_fronds with user-entered moisture 10 % (example input): LHV ${lp.low.toFixed(1)} / ${lp.likely.toFixed(1)} / ${lp.high.toFixed(1)}`);

// 5. Quantity geometry: 1 m reference = 100 px, pile 400 px wide, 150 px high
const p = pileSize({ referenceLengthM: 1, reference: { x1: 0, y1: 0, x2: 100, y2: 0 }, width: { x1: 0, y1: 0, x2: 400, y2: 0 }, height: { x1: 0, y1: 0, x2: 0, y2: 150 }, depthToWidth: [0.8, 1.2] });
console.log(`\nPile 4 m wide, 1.5 m high, depth 0.8–1.2 × width: volume ${p.volumeM3.low.toFixed(1)} / ${p.volumeM3.likely.toFixed(1)} / ${p.volumeM3.high.toFixed(1)} m³`);
const straw = CATEGORIES[1];
const mass = pileMassKg(p.volumeM3, bulkDensity(straw, "chopped"))!;
const kwh = energyKWh(mass, lhvRange(straw)!);
console.log(`Same pile of chopped straw: ${mass.low.toFixed(0)} / ${mass.likely.toFixed(0)} / ${mass.high.toFixed(0)} kg, ${kwh.low.toFixed(0)} / ${kwh.likely.toFixed(0)} / ${kwh.high.toFixed(0)} kWh chemical energy`);
console.log("Whole straw:", pileMassKg(p.volumeM3, bulkDensity(straw, "whole")) === null ? "mass unknown (TODO), as intended" : "UNEXPECTED");
const pt = CATEGORIES[0].perTree!;
const palmMass = massFromTrees(100, pt.dryKgPerTree);
const palmKWh = energyKWh(palmMass, lhvRange(CATEGORIES[0], 0)!);
console.log(`Fronds per palm (dry kg): ${pt.dryKgPerTree.low.toFixed(1)} / ${pt.dryKgPerTree.likely.toFixed(1)} / ${pt.dryKgPerTree.high.toFixed(1)}`);
console.log(`100 palms: ${palmMass.low.toFixed(0)} / ${palmMass.likely.toFixed(0)} / ${palmMass.high.toFixed(0)} kg dry fronds, ${palmKWh.low.toFixed(0)} / ${palmKWh.likely.toFixed(0)} / ${palmKWh.high.toFixed(0)} kWh chemical energy`);
console.log("PVC warning:", thermalWarnings([1, 3]).length === 1 ? "shown" : "MISSING");

// 6. Carbon conversion implied by each experiment (assumes GAS is in normal m³, 0 °C / 1 atm)
import { NORMAL_M3_PER_MOL } from "../lib/equilibrium";
const ccs: number[] = [];
const d2: Record<string, number[]> = { H2: [], CO: [], CO2: [], CH4: [], yield: [] };
for (const r of rows) {
  const fuel = { C: r["C (%)"], H: r["H (%)"], O: r["O (%)"], N: r["N (%)"], S: r["S (%)"], ash: r["ash (%)"] };
  const carbonGasMol = (r["GAS (m3/kg biom)"] * (r["volCO (%)"] + r["volCO2 (%)"] + r["volCH4 (%)"]) / 100) / NORMAL_M3_PER_MOL;
  const cc = carbonGasMol / ((fuel.C * 10) / 12.011);
  ccs.push(cc);
  const res = equilibrium({ fuel, moisturePct: r["MC (%)"], T: r["T (K)"], o2PerKg: r["SR"] * stoichO2PerKg(fuel), steamPerKg: r["SBR"], carbonConversion: Math.min(cc, 1) });
  const sum = res.moles.H2 + res.moles.CO + res.moles.CO2 + res.moles.CH4;
  for (const k of keys) d2[k].push((100 * res.moles[k]) / sum - r[col[k]]);
  d2.yield.push(sum * NORMAL_M3_PER_MOL - r["GAS (m3/kg biom)"]);
}
const sorted = [...ccs].sort((a, b) => a - b);
console.log(`\nCarbon conversion implied by the 30 experiments: min ${sorted[0].toFixed(2)}, median ${sorted[15].toFixed(2)}, max ${sorted[29].toFixed(2)}`);
console.log("Equilibrium with that carbon conversion, minus measured:");
for (const [k, d] of Object.entries(d2)) console.log(`  ${k.padEnd(6)} mean ${mean(d).toFixed(2).padStart(7)}   mean |diff| ${mean(d.map(Math.abs)).toFixed(2)}`);
