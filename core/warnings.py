"""تحذيرات السلامة والتشغيل. كل عنصر: (level, msg_ar) و level ∈ error|warning|info."""


def check(fs: dict, process: str = None, T_C: float = None) -> list:
    """STUB: replace with real model"""
    out = []
    if fs["Cl"] >= 0.5:
        out.append(("error", f"الكلور {fs['Cl']:.1f}%: خطر تكوّن غاز HCl والديوكسينات. "
                             "يلزم غسيل غازات ونظام معالجة، أو استبعاد المادة."))
    if fs["S"] >= 0.5:
        out.append(("warning", f"الكبريت {fs['S']:.1f}%: انبعاثات SO2/H2S، يلزم تنقية الغاز."))
    if fs["moisture"] >= 30:
        out.append(("warning", f"الرطوبة {fs['moisture']:.0f}%: يلزم تجفيف مسبق، "
                               "وإلا تنخفض الكفاءة كثيراً."))
    if fs["ash"] >= 15:
        out.append(("warning", f"الرماد {fs['ash']:.0f}%: خطر تكتّل الرماد وانصهاره (slagging)."))
    if process == "gasification" and T_C is not None and T_C < 800:
        out.append(("warning", f"حرارة التغويز {T_C:.0f}°C أقل من 800°C: قطران (tar) مرتفع."))
    out.append(("info", "هذه تقديرات أولية للمحاكاة، وليست بديلاً عن مهندس مختص."))
    return out
