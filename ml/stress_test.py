"""Stress test: one million random inputs through both exported ONNX models, checking physics.

Inputs: a real feedstock (68 measured ones in data_NEW_biomasses.csv) + random conditions inside the
model's valid ranges. Checks on every output:
  * no NaN / inf, nothing negative, low <= likely <= high
  * gasification: H2+CO+CO2+CH4 likely (before the app's rescale) near 100
  * energy: gas energy (likely yield x likely-composition LHV) <= fuel LHV as fed (cold gas efficiency <= 100 %)
  * pyrolysis: biochar likely + bio-oil likely <= 100
Gas LHV: H2 241.83, CO 282.99, CH4 802.31 kJ/mol (same as equilibrium.ts), 0.022414 Nm3/mol.
Fuel LHV as fed = (HHV - 2.443 * 9 * H/100) * (1 - M/100) - 2.443 * M/100  [MJ/kg], 2.443 MJ/kg = latent heat of water at 25 C.
Run: python stress_test.py [--n 1000000]
"""

import argparse
import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
import pandas as pd

ROOT = Path(__file__).parent
WEB = ROOT.parent / "web/public/models"


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=1_000_000)
    n = ap.parse_args().n
    rng = np.random.default_rng(11)
    feeds = pd.read_csv(ROOT / "data/gasification/data_NEW_biomasses.csv")
    f = feeds.iloc[rng.integers(0, len(feeds), n)].reset_index(drop=True)
    report = {}

    # ---- gasification
    meta = json.loads((WEB / "products.json").read_text())
    vr = meta["valid_ranges"]
    u = lambda k: rng.uniform(*vr[k], n)
    T, SR, SBR, MC = u("T_K"), u("SR"), u("SBR"), u("MC_pct")
    stoich = (f["C (%)"] * 10 / 12.011 + f["H (%)"] * 10 / 1.008 / 4 + f["S (%)"] * 10 / 32.06 - f["O (%)"] * 10 / 15.999 / 2).to_numpy()
    SA = np.where(SBR == 0, 0, (SBR * 1000 / 18.015) / (SR * stoich / 0.20946))
    cols = {"C_pct": "C (%)", "H_pct": "H (%)", "N_pct": "N (%)", "S_pct": "S (%)", "O_pct": "O (%)", "ash_pct": "ash (%)",
            "VM_pct": "VM (%)", "FC_pct": "FC (%)", "HHV_MJ_per_kg": "HHVbiom (MJ/kg)"}
    val = {**{k: f[c].to_numpy() for k, c in cols.items()}, "MC_pct": MC, "T_K": T, "SR": SR, "SA": SA, "SBR": SBR}
    from physics_features import physics
    ph = physics(pd.DataFrame({"C (%)": val["C_pct"], "H (%)": val["H_pct"], "O (%)": val["O_pct"], "S (%)": val["S_pct"],
                               "MC (%)": MC, "SR": SR, "SBR": SBR}))
    val.update({k: ph[k].to_numpy() for k in ph})
    x = np.stack([val[k] for k in meta["input"]["order"]], 1).astype(np.float32)
    sess = ort.InferenceSession(str(WEB / "products.onnx"))
    names = [o.name for o in sess.get_outputs()]
    out = {}
    for i in range(0, n, 200_000):
        for k, v in zip(names, sess.run(None, {meta["input"]["name"]: x[i:i + 200_000]})):
            out.setdefault(k, []).append(v)
    out = {k: np.concatenate(v) for k, v in out.items()}
    g = {}
    for k, v in out.items():
        g[k] = dict(nan_or_inf=int((~np.isfinite(v)).sum()), negative=int((v < 0).sum()),
                    unordered=int(((v[:, 0] > v[:, 1]) | (v[:, 1] > v[:, 2])).sum()))
    s = sum(out[k][:, 1] for k in ["H2_vol_pct", "CO_vol_pct", "CO2_vol_pct", "CH4_vol_pct"])
    lhv_gas = (out["H2_vol_pct"][:, 1] * 241.83 + out["CO_vol_pct"][:, 1] * 282.99 + out["CH4_vol_pct"][:, 1] * 802.31) / s / 0.022414 / 1000  # MJ/Nm3
    fuel = (f["HHVbiom (MJ/kg)"].to_numpy() - 2.443 * 9 * f["H (%)"].to_numpy() / 100) * (1 - MC / 100) - 2.443 * MC / 100
    cge = out["gas_yield_m3_per_kg"][:, 1] * lhv_gas / fuel
    g["sum_likely_pct"] = dict(p1=round(float(np.percentile(s, 1)), 1), median=round(float(np.median(s)), 1), p99=round(float(np.percentile(s, 99)), 1))
    ok = np.isfinite(cge)  # some feedstocks have no measured HHV -> skipped here
    hi = ok & (cge > 1)
    g["cold_gas_efficiency_likely"] = dict(rows=int(ok.sum()), p1=round(float(np.percentile(cge[ok], 1)), 3),
                                           median=round(float(np.median(cge[ok])), 3), p99=round(float(np.percentile(cge[ok], 99)), 3),
                                           share_above_1=round(float(hi.sum() / ok.sum()), 5), max=round(float(cge[ok].max()), 3),
                                           above_1_median_SBR=round(float(np.median(SBR[hi])), 2) if hi.any() else None,
                                           above_1_median_SR=round(float(np.median(SR[hi])), 2) if hi.any() else None,
                                           all_median_SBR=round(float(np.median(SBR)), 2))
    report["gasification"] = g

    # ---- pyrolysis
    pm = json.loads((WEB / "pyrolysis.json").read_text())
    pv = pm["valid_ranges"]
    pval = {k: rng.uniform(*pv[k], n) for k in pm["input"]["order"]}
    for k, c in {"C_pct": "C (%)", "H_pct": "H (%)", "N_pct": "N (%)", "ash_pct": "ash (%)", "VM_pct": "VM (%)", "FC_pct": "FC (%)"}.items():
        if k in pval:
            pval[k] = f[c].to_numpy()
    for k in pval:  # the app passes unknown rig settings as NaN: test that too for a quarter of rows
        if k not in ("T_C",) and not k.endswith("_pct"):
            pval[k][rng.random(n) < 0.25] = np.nan
    px = np.stack([pval[k] for k in pm["input"]["order"]], 1).astype(np.float32)
    ps = ort.InferenceSession(str(WEB / "pyrolysis.onnx"))
    pn = [o.name for o in ps.get_outputs()]
    po = {}
    for i in range(0, n, 200_000):
        for k, v in zip(pn, ps.run(None, {pm["input"]["name"]: px[i:i + 200_000]})):
            po.setdefault(k, []).append(v)
    po = {k: np.concatenate(v) for k, v in po.items()}
    p = {k: dict(nan_or_inf=int((~np.isfinite(v)).sum()), negative=int((v < 0).sum()),
                 unordered=int(((v[:, 0] > v[:, 1]) | (v[:, 1] > v[:, 2])).sum()), above_100=int((v[:, 1] > 100).sum()))
         for k, v in po.items()}
    tot = po["biochar_wt_pct"][:, 1] + po["bio_oil_wt_pct"][:, 1]
    p["char_plus_oil_likely"] = dict(median=round(float(np.median(tot)), 1), p99=round(float(np.percentile(tot, 99)), 1),
                                     share_above_100=round(float((tot > 100).mean()), 5))
    report["pyrolysis"] = p
    report["n"] = n
    (ROOT / "artifacts/stress_test.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
