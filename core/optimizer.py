"""اختيار أفضل عملية وجهاز وظروف تشغيل لهدف معيّن (بحث شبكي بسيط)."""
from core import combustion, gasification, pyrolysis
from core.energy import EFFICIENCY
from core.equipment import EQUIPMENT, PROCESS_AR

GOAL_AR = {"electricity": "كهرباء", "hydrogen": "هيدروجين", "oil": "زيت وقود", "biochar": "فحم حيوي"}
# وحدة الدرجة (score) لكل هدف — للعرض في الواجهة
GOAL_UNITS = {"electricity": "kWh/kg", "hydrogen": "g H2/kg", "oil": "kg زيت/kg", "biochar": "kg فحم/kg"}
# الجهاز المقترح شراؤه إذا لم يملك المعالج جهازاً مناسباً
MISSING_HINT = {"electricity": "downdraft", "hydrogen": "fluidized_bed", "oil": "fast_pyro", "biochar": "pyro_kiln"}


def _steps(lo, hi, n):
    return [lo + (hi - lo) * i / (n - 1) for i in range(n)] if hi > lo else [lo]


def _score(goal, process, r):
    if goal == "electricity":
        mj = {"gasification": r.get("gas_energy_MJ_per_kg"), "pyrolysis": r.get("oil_energy_MJ_per_kg"),
              "combustion": r.get("heat_MJ_per_kg")}[process]
        return mj / 3.6 * EFFICIENCY[process]
    if goal == "hydrogen":
        return r["H2_g_per_kg"] if process == "gasification" else 0.0
    if goal == "oil":
        return r["oil_kg_per_kg"] if process == "pyrolysis" else 0.0
    if goal == "biochar":
        return r["char_kg_per_kg"] if process == "pyrolysis" else 0.0
    return 0.0


def _best_for_device(fs, goal, dev_id):
    dev = EQUIPMENT[dev_id]
    proc = dev["process"]
    best = None
    if proc == "gasification":
        for T in _steps(*dev["T"], 6):
            for ER in _steps(*dev["ER"], 5):
                for SB in _steps(*dev["SB"], 3):
                    r = gasification.run(fs, T, ER, SB)
                    cand = ({"T_C": round(T), "ER": round(ER, 2), "SB": round(SB, 2)}, r)
                    s = _score(goal, proc, r)
                    if best is None or s > best[0]:
                        best = (s, *cand)
    elif proc == "pyrolysis":
        for T in _steps(*dev["T"], 7):
            for rate in dev["rates"]:
                r = pyrolysis.run(fs, T, rate)
                s = _score(goal, proc, r)
                if best is None or s > best[0]:
                    best = (s, {"T_C": round(T), "rate": rate}, r)
    else:
        ea = 1.5
        r = combustion.run(fs, ea)
        best = (_score(goal, proc, r), {"T_C": round(sum(dev["T"]) / 2), "excess_air": ea}, r)
    s, cond, r = best
    return {"process": proc, "equipment": dev_id, "conditions": cond, "score": round(s, 3), "result": r}


def recommend(fs: dict, goal: str, equipment=None) -> dict:
    """STUB: replace with real model
    equipment=None ← اقترح أفضل جهاز من كل الأجهزة. قائمة ← ابحث في أجهزة المعالج فقط."""
    devices = list(equipment) if equipment else list(EQUIPMENT)
    per_process = {}
    for dev_id in devices:
        c = _best_for_device(fs, goal, dev_id)
        cur = per_process.get(c["process"])
        if cur is None or c["score"] > cur["score"]:
            per_process[c["process"]] = c

    valid = [c for c in per_process.values() if c["score"] > 0]
    best = max(valid, key=lambda c: c["score"]) if valid else None
    goal_ar = GOAL_AR.get(goal, goal)

    if best is None:
        need = EQUIPMENT[MISSING_HINT[goal]]["name_ar"]
        why = (f"لا يوجد بين أجهزتك جهاز يحقق هدف «{goal_ar}». "
               f"الجهاز الناقص المقترح: {need}\u200f.")
    else:
        dev_ar = EQUIPMENT[best["equipment"]]["name_ar"]
        proc_ar = PROCESS_AR[best["process"]]
        why = (f"أفضل طريق لإنتاج {goal_ar} من «{fs['name_ar']}» هو {proc_ar} باستخدام {dev_ar}\u200f، "
               f"لأنه يعطي أعلى ناتج ({best['score']:.2f} {GOAL_UNITS[goal]}) ضمن حدود تشغيل الجهاز.")
        if fs["moisture"] >= 30:
            why += " الرطوبة العالية تخفض الناتج، فالتجفيف المسبق يحسّن النتيجة."
        if fs["Cl"] >= 0.5:
            why += " تنبيه: المادة تحتوي كلوراً عالياً، راجع التحذيرات قبل التشغيل."
    return {"best": best, "per_process": per_process, "why": why}
