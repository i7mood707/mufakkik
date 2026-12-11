"""قاعدة بيانات المواد الخام (data/feedstocks.csv).

الأعمدة C,H,O,N,S,Cl,ash بنسبة وزنية % على أساس جاف،
moisture % كما هي مستلمة، HHV بوحدة MJ/kg على أساس جاف.
test_only=1 تعني أن المادة للاختبار فقط ولا تُستخدم في التدريب أبداً.
"""
import csv
from functools import lru_cache
from pathlib import Path

_CSV = Path(__file__).resolve().parent.parent / "data" / "feedstocks.csv"
_NUM = ("C", "H", "O", "N", "S", "Cl", "ash", "moisture", "HHV")
_KEYS = ("id", "name_ar", "category") + _NUM + ("test_only",)


@lru_cache(maxsize=1)
def _load() -> dict:
    rows = {}
    with open(_CSV, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = {"id": r["id"], "name_ar": r["name_ar"], "category": r["category"]}
            for k in _NUM:
                d[k] = float(r[k] or 0)
            d["test_only"] = r["test_only"].strip() == "1"
            d["_resin_code"] = int(r["resin_code"]) if r["resin_code"].strip() else None
            rows[d["id"]] = d
    return rows


def _public(d: dict) -> dict:
    # نُرجع نسخة بالمفاتيح المتفق عليها فقط
    return {k: d[k] for k in _KEYS}


def get(id: str) -> dict:
    """يرجع مادة واحدة بالمعرّف. يرفع KeyError إذا لم توجد."""
    return _public(_load()[id])


def all(include_test: bool = True) -> list:
    """كل المواد. include_test=False يستبعد مواد الاختبار (مثل سعف النخيل)."""
    return [_public(d) for d in _load().values() if include_test or not d["test_only"]]


def by_resin_code(n: int):
    """يرجع البلاستيك حسب رمز إعادة التدوير (1–7) أو None."""
    for d in _load().values():
        if d["_resin_code"] == n:
            return _public(d)
    return None
