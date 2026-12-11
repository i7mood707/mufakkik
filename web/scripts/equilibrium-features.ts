// Writes ml/data/gasification/equilibrium_features.csv: equilibrium prediction for each
// experiment (same TS code the app runs), used as physics features by ml/tune_products.py.
import { readFileSync, writeFileSync } from "node:fs";
import { equilibrium, stoichO2PerKg } from "../lib/equilibrium";
// usage: node ... equilibrium-features.ts [input.csv output.csv]  (default: the Gil data)
const path = process.argv[2] ?? new URL("../../ml/data/gasification/data_GASIF_biomass.csv", import.meta.url);
const outPath = process.argv[3] ?? new URL("../../ml/data/gasification/equilibrium_features.csv", import.meta.url);
const lines = readFileSync(path, "utf8").trim().split(/\r?\n/);
const head = lines[0].split(",");
const out = ["eq_H2,eq_CO,eq_CO2,eq_CH4,eq_gas_Nm3_per_kg"];
for (const l of lines.slice(1)) {
  // quoted text fields (literature file) are skipped; empty numbers (N, S not reported) count as 0
  const cells = l.match(/("[^"]*"|[^,]*)(,|$)/g)!.map((c) => c.replace(/,$/, ""));
  const r = Object.fromEntries(cells.map((v, i) => [head[i], +v || 0]));
  const fuel = { C: r["C (%)"], H: r["H (%)"], O: r["O (%)"], N: r["N (%)"], S: r["S (%)"], ash: r["ash (%)"] };
  let e;
  try {
    e = equilibrium({ fuel, moisturePct: r["MC (%)"], T: r["T (K)"], o2PerKg: r["SR"] * stoichO2PerKg(fuel), steamPerKg: r["SBR"] });
  } catch (err) {
    console.log(`row ${r["BIOMASS"] || cells[0]}: ${(err as Error).message} -> empty`);
    out.push(",,,,");
    continue;
  }
  const sum = e.moles.H2 + e.moles.CO + e.moles.CO2 + e.moles.CH4;
  const pct = (v: number) => ((100 * v) / sum).toFixed(4);
  out.push([pct(e.moles.H2), pct(e.moles.CO), pct(e.moles.CO2), pct(e.moles.CH4), (e.dryGasNm3PerKg * sum / (sum + e.moles.N2)).toFixed(4)].join(","));
}
writeFileSync(outPath, out.join("\n") + "\n");
console.log(`${out.length - 1} rows written`);
