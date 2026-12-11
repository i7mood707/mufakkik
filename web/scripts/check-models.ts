// Run: node --import ./scripts/ts-resolve.mjs scripts/check-models.ts   (from /web)
// Uses the Python onnxruntime in ml/.venv as the model runner, so no npm install is needed.
import { readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { featureRow, predictProducts, type RunModel, type ProductsMeta } from "../lib/products";
import { processOptions } from "../lib/processor";
import { MEASURED, CATEGORIES, bulkDensity } from "../lib/feedstock";
import { RESINS } from "../lib/plastics";

const PY = new URL("../../ml/.venv/bin/python", import.meta.url).pathname;

const meta: ProductsMeta = JSON.parse(readFileSync(new URL("../public/models/products.json", import.meta.url), "utf8"));
const pyMeta = JSON.parse(readFileSync(new URL("../public/models/pyrolysis.json", import.meta.url), "utf8"));

const runner = (MODEL: string): RunModel => async (name, feats, rows, cols) => {
  const code = `import sys,json,numpy as np,onnxruntime as ort
s=ort.InferenceSession(sys.argv[1]); x=np.array(json.loads(sys.stdin.read()),dtype=np.float32).reshape(${rows},${cols})
o=s.run(None,{"${name}":x}); print(json.dumps({n.name:v.ravel().tolist() for n,v in zip(s.get_outputs(),o)}))`;
  const out = execFileSync(PY, ["-I", "-c", code, MODEL], { input: JSON.stringify(Array.from(feats)) }).toString();
  const obj = JSON.parse(out);
  return Object.fromEntries(Object.entries(obj).map(([k, v]) => [k, Float32Array.from(v as number[])]));
};
const run = runner(new URL("../public/models/products.onnx", import.meta.url).pathname);
const runPy = runner(new URL("../public/models/pyrolysis.onnx", import.meta.url).pathname);

// 1. Feature building reproduces the dataset's SA column
const csv = readFileSync(new URL("../../ml/data/gasification/data_GASIF_biomass.csv", import.meta.url), "utf8").trim().split(/\r?\n/);
const head = csv[0].split(",");
const rows = csv.slice(1).map((l) => Object.fromEntries(l.split(",").map((v, i) => [head[i], i ? +v : v])));
let worstSA = 0;
for (const r of rows) {
  const f = { id: r.BIOMASS, name: r.BIOMASS, group: "", reference: "",
    ultimateDry: { C: r["C (%)"], H: r["H (%)"], O: r["O (%)"], N: r["N (%)"], S: r["S (%)"], ash: r["ash (%)"] },
    proximateDry: { VM: r["VM (%)"], FC: r["FC (%)"] }, moisturePct: r["MC (%)"], hhvMJPerKgDry: r["HHVbiom (MJ/kg)"] };
  const x = featureRow(f, { T_K: r["T (K)"], SR: r.SR, SBR: r.SBR }, r["MC (%)"], meta.input.order);
  worstSA = Math.max(worstSA, Math.abs(x[meta.input.order.indexOf("SA")] / r.SA - 1));
}
console.log(`SA rebuilt from SR and SBR: worst relative difference ${(100 * worstSA).toFixed(1)} % over ${rows.length} rows`);

// 2. Products for wheat straw at conditions inside the data
const whe = MEASURED.find((m) => m.id === "WHE")!;
const cond = { T_K: 1173, SR: 0.25, SBR: 1.0 };
const p = await predictProducts(run, meta, whe, cond, whe.moisturePct!);
const f = (r: { low: number; likely: number; high: number }, d = 1) => `${r.low.toFixed(d)} / ${r.likely.toFixed(d)} / ${r.high.toFixed(d)}`;
console.log(`\nWheat straw, 1173 K, SR 0.25, 1 kg steam/kg:`);
for (const [k, v] of Object.entries(p.volPct)) console.log(`  ${k.padEnd(4)} ${f(v)} vol %`);
console.log(`  gas  ${f(p.gasNm3PerKg, 2)} Nm³/kg   energy ${f(p.gasKWhPerKg, 2)} kWh/kg`);
console.log(`  out of range: ${p.outOfRange.length ? p.outOfRange.join("; ") : "none"}`);

// 2b. Air gasification (no steam), now covered by the literature runs
const air = await predictProducts(run, meta, whe, { T_K: 1073, SR: 0.3, SBR: 0 }, whe.moisturePct!);
console.log(`\nWheat straw, air gasification 1073 K, ER 0.3, no steam:`);
for (const [k, v] of Object.entries(air.volPct)) console.log(`  ${k.padEnd(4)} ${f(v)} vol %`);
console.log(`  gas  ${f(air.gasNm3PerKg, 2)} Nm³/kg   energy ${f(air.gasKWhPerKg, 2)} kWh/kg`);
console.log(`  out of range: ${air.outOfRange.length ? air.outOfRange.join("; ") : "none"}`);
console.log(`  note: ${air.noteAr}`);

// 3. Processor options: 1 t chopped straw, gasifier + boiler, no efficiencies given
const opts = await processOptions(
  { feedstock: whe, massKg: { low: 800, likely: 1000, high: 1200 }, moisturePct: whe.moisturePct!, equipment: ["gasification", "pyrolysis", "combustion"], gasifier: cond, pyrolyzer: { T_C: 500 } },
  { products: { run, meta }, pyrolysis: { run: runPy, meta: pyMeta } },
);
console.log("\nProcessor, ~1 t wheat straw, has gasifier + pyrolyzer + boiler (pyrolysis at 500 °C, other settings unknown):");
for (const o of opts) {
  console.log(`  ${o.process.padEnd(12)} available=${o.available}  feed energy ${f(o.feedEnergyKWh, 0)} kWh${o.pyrolysis ? `  biochar ${f(o.pyrolysis.biochar)} % = ${f(o.pyrolysis.biocharKg!, 0)} kg, bio-oil ${f(o.pyrolysis.bioOil)} %, gas by diff ${o.pyrolysis.gasByDifference.toFixed(0)} %` : ""}${o.gas ? `  gas energy ${f(o.gas.totalGasKWh, 0)} kWh  (equilibrium ceiling H2 ${o.gas.equilibriumCeiling?.dryVolPct.H2.toFixed(0)} %)` : ""}`);
  for (const r of o.reasonsAr) console.log(`      - ${r}`);
}

// 4. PVC blocks thermal routes
const pvc = await processOptions({ feedstock: whe, massKg: { low: 1, likely: 1, high: 1 }, moisturePct: 5, equipment: ["gasification", "pyrolysis", "combustion"], resinCodes: [3] });
console.log(`\nWith PVC: any process available? ${pvc.some((o) => o.available)}`);

// 5. Out-of-range warning
const hot = await predictProducts(run, meta, whe, { T_K: 1300, SR: 0.4, SBR: 3 }, 10);
console.log(`Outside data: ${hot.outOfRange.join("; ")}`);
console.log(`Plastics with HHV: ${RESINS.filter((r) => r.hhvMJPerKg != null).map((r) => `${r.abbr} ${r.hhvMJPerKg}`).join(", ")}`);
