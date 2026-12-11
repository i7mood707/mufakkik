// The 6 element-balance features must be identical in the app (lib/products.ts) and in training
// (ml/physics_features.py). Compares both on every measured feedstock x 4 conditions.
// Run: node --import ./scripts/ts-resolve.mjs scripts/check-physics-features.ts   (from /web)
import { execFileSync } from "node:child_process";
import { physicsFeatures } from "../lib/products";
import { MEASURED } from "../lib/feedstock";

const PY = new URL("../../ml/.venv/bin/python", import.meta.url).pathname;
const ML = new URL("../../ml/", import.meta.url).pathname;
const conds = [{ T_K: 1073, SR: 0.3, SBR: 0 }, { T_K: 1173, SR: 0.2, SBR: 1 }, { T_K: 973, SR: 0.45, SBR: 0.5 }, { T_K: 1100, SR: 0.1, SBR: 2 }];
const rows: Record<string, number>[] = [];
const ts: Record<string, number>[] = [];
for (const f of MEASURED) for (const c of conds) {
  const mc = f.moisturePct ?? 10;
  const u = f.ultimateDry;
  rows.push({ "C (%)": u.C, "H (%)": u.H, "O (%)": u.O, "S (%)": u.S ?? 0, "MC (%)": mc, SR: c.SR, SBR: c.SBR });
  ts.push(physicsFeatures(u, c, mc));
}
const code = `import sys,json,pandas as pd
sys.path.insert(0, sys.argv[1])
from physics_features import physics
print(physics(pd.DataFrame(json.loads(sys.stdin.read()))).to_json(orient="records"))`;
const py: Record<string, number>[] = JSON.parse(execFileSync(PY, ["-c", code, ML], { input: JSON.stringify(rows) }).toString());
let worst = 0;
py.forEach((p, i) => { for (const k of Object.keys(p)) worst = Math.max(worst, Math.abs(p[k] - ts[i][k]) / Math.max(1e-9, Math.abs(p[k]))); });
console.log(`${py.length} rows, 6 features: worst relative difference TS vs Python ${worst.toExponential(2)}`);
if (!(worst < 1e-9)) process.exit(1);
