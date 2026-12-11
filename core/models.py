"""طبقة نماذج الذكاء الاصطناعي (تُضاف لاحقاً).

الفكرة: كل دالة فيزيائية (gasification.run ...) تمرّر نتيجتها على apply_correction().
اليوم لا توجد نماذج، فترجع النتيجة كما هي. عندما تضع ملف نموذج في ml/artifacts/
وتكمل _CORRECTORS أدناه، تتحسن النتائج تلقائياً بدون أي تعديل في الواجهة.
"""
from pathlib import Path

ARTIFACTS = Path(__file__).resolve().parent.parent / "ml" / "artifacts"

# اسم الملف المتوقع لكل نموذج  ←  الاسم العربي الظاهر في الواجهة
_MODELS = {
    "gasification_correction.joblib": "نموذج تصحيح التغويز",
    "pyrolysis_correction.joblib": "نموذج تصحيح الانحلال الحراري",
    "image_classifier.onnx": "مصنّف صور المخلفات",
    "quantity_estimator.onnx": "مقدّر الكمية من الصورة",
}


def model_status() -> dict:
    """STUB: replace with real model
    يرجع {الاسم العربي: هل ملف النموذج موجود؟}"""
    return {name_ar: (ARTIFACTS / fname).exists() for fname, name_ar in _MODELS.items()}


def apply_correction(process: str, fs: dict, inputs: dict, result: dict) -> dict:
    """STUB: replace with real model
    نقطة توصيل نموذج التصحيح. حالياً ترجع النتيجة بدون تغيير.
    لاحقاً: حمّل النموذج، صحّح القيم، وغيّر result["source"] إلى "physics+ML"."""
    return result


def classify_image(image_bytes: bytes):
    """STUB: replace with real model
    يصنّف صورة المخلفات إلى معرّف مادة. يرجع None حالياً."""
    return None


def estimate_quantity(image_bytes: bytes, ref, fs_id: str):
    """STUB: replace with real model
    يقدّر الكمية (kg) من صورة مع جسم مرجعي. يرجع None حالياً."""
    return None
