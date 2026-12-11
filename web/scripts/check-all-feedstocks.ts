// Every feedstock in the app x a grid of conditions through the full pipeline (processOptions).
// Fails if anything throws, returns NaN, breaks low <= likely <= high, or gives gas energy above feed energy.
// Run: node --import ./scripts/ts-resolve.mjs scripts/check-all-feedstocks.ts   (from /web)
import { readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import type { RunModel, ProductsMeta } from "../lib/products";
import { processOptions } from "../lib/processor";
import { MEASURED } from "../lib/feedstock";

const PY = new URL("../../ml/.venv/bin/python", import.meta.url).pathname;
const meta: ProductsMeta = JSON.parse(readFileSync(new URL("../public/models/products.json", import.meta.url), "utf8"));
const pyMeta = JSON.parse(readFileSync(new URL("../public/models/pyrolysis.json", import.meta.url), "utf8"));
// one Python call per prediction: slow (~30 s in all) but the same runner as check-models.ts
const runner = (MODEL: string): RunModel => async (name, feats, rows, cols) => {
  const code = `import sys,json,numpy as np,onnxruntime as ort
s=ort.InferenceSession(sys.argv[1]); x=np.array(json.loads(sys.stdin.read()),dtype=np.float32).reshape(${rows},${cols})
o=s.run(None,{"${name}":x}); print(json.dumps({n.name:v.ravel().tolist() for n,v in zip(s.get_outputs(),o)}))`;
  const out = execFileSync(PY, ["-I", "-c", code, MODEL], { input: JSON.stringify(Array.from(feats)) }).toString();
  return Object.fromEntries(Object.entries(JSON.parse(out)).map(([k, v]) => [k, Float32Array.from(v as number[])]));
};
const models = {
  products: { run: runner(new URL("../public/models/products.onnx", import.meta.url).pathname), meta },
  pyrolysis: { run: runner(new URL("../public/models/pyrolysis.onnx", import.meta.url).pathname), meta: pyMeta },
};

const CONDS = [
  { gasifier: { T_K: 1073, SR: 0.3, SBR: 0 }, pyrolyzer: { T_C: 450 } },   // air gasification, slow pyrolysis
  { gasifier: { T_K: 1173, SR: 0.2, SBR: 1 }, pyrolyzer: { T_C: 600 } },   // O2-steam
  { gasifier: { T_K: 973, SR: 0.4, SBR: 0.5 }, pyrolyzer: { T_C: 350 } },  // edge of the data
];
const problems: string[] = [];
let n = 0;
const bad = (r: { low: number; likely: number; high: number }) =>
  ![r.low, r.likely, r.high].every(Number.isFinite) || r.low > r.likely + 1e-6 || r.likely > r.high + 1e-6;
for (const f of MEASURED) {
  const moisture = f.moisturePct ?? 10; // the app asks the user when moisture is unknown
  for (const c of CONDS) {
    n++;
    try {
      const opts = await processOptions(
        { feedstock: f, massKg: { low: 900, likely: 1000, high: 1100 }, moisturePct: moisture,
          equipment: ["gasification", "pyrolysis", "combustion"], ...c },
        models,
      );
      for (const o of opts) {
        if (bad(o.feedEnergyKWh)) problems.push(`${f.id} ${o.process}: feed energy ${JSON.stringify(o.feedEnergyKWh)}`);
        if (o.gas) {
          for (const [k, v] of Object.entries(o.gas.volPct)) if (bad(v)) problems.push(`${f.id} ${k} ${JSON.stringify(v)}`);
          if (bad(o.gas.totalGasKWh)) problems.push(`${f.id} gas kWh ${JSON.stringify(o.gas.totalGasKWh)}`);
          if (o.gas.totalGasKWh.likely > o.feedEnergyKWh.likely + 1e-6) problems.push(`${f.id} gas energy above feed`);
        }
        if (o.pyrolysis && (bad(o.pyrolysis.biochar) || bad(o.pyrolysis.bioOil))) problems.push(`${f.id} pyrolysis ${JSON.stringify(o.pyrolysis.biochar)}`);
      }
    } catch (e) {
      problems.push(`${f.id} ${JSON.stringify(c.gasifier)}: threw ${(e as Error).message}`);
    }
  }
}
console.log(`${MEASURED.length} feedstocks x ${CONDS.length} conditions = ${n} full runs; problems: ${problems.length}`);
for (const p of problems.slice(0, 30)) console.log("  " + p);
if (problems.length) process.exit(1);
