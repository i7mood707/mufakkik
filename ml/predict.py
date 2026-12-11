"""Try the exported ONNX model on your own photos.

    python predict.py data/test_photos          # a folder or a single image
Also writes artifacts/predictions.jpg, a sheet showing each photo with its prediction.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageDraw, ImageFont, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()
ML = Path(__file__).resolve().parent
EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".heic"}


def preprocess(image: Image.Image, spec: dict) -> np.ndarray:
    # Same steps as training: shorter side to 256, centre crop 224, normalise.
    side, crop = spec["resize_shorter_side"], spec["center_crop"]
    width, height = image.size
    if width <= height:
        image = image.resize((side, int(side * height / width)), Image.BILINEAR)
    else:
        image = image.resize((int(side * width / height), side), Image.BILINEAR)
    left, top = round((image.width - crop) / 2), round((image.height - crop) / 2)
    pixels = np.asarray(image.crop((left, top, left + crop, top + crop)), np.float32) / 255
    pixels = (pixels - spec["mean"]) / spec["std"]
    return pixels.transpose(2, 0, 1)[None].astype(np.float32)


def main():
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ML / "data" / "test_photos"
    paths = [target] if target.is_file() else sorted(
        p for p in target.rglob("*") if p.suffix.lower() in EXTENSIONS and not p.name.startswith("."))
    if not paths:
        raise SystemExit(f"No images in {target}")
    labels = json.loads((ML / "artifacts" / "labels.json").read_text())
    session = ort.InferenceSession(str(ML / "artifacts" / "classifier.onnx"), providers=["CPUExecutionProvider"])

    cell, caption, columns = 240, 44, min(6, len(paths))
    sheet = Image.new("RGB", (columns * cell, math.ceil(len(paths) / columns) * (cell + caption)), "white")
    draw, font = ImageDraw.Draw(sheet), ImageFont.load_default(size=15)
    for index, path in enumerate(paths):
        with Image.open(path) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGB")
        probs = session.run(None, {"image": preprocess(image, labels["input"])})[0][0]
        first, second = probs.argsort()[::-1][:2]
        name, confidence = labels["classes"][first], probs[first]
        unsure = "  (unsure)" if confidence < labels["confidence_threshold"] else ""
        shown = path.relative_to(target) if target.is_dir() else path.name
        print(f"{str(shown):<32} {name:<12} {confidence:6.1%}   then {labels['classes'][second]} "
              f"{probs[second]:.1%}{unsure}")
        x, y = index % columns * cell, index // columns * (cell + caption)
        sheet.paste(ImageOps.fit(image, (cell - 6, cell - 6)), (x + 3, y + 3))
        draw.text((x + 6, y + cell), f"{name} {confidence:.0%}{unsure}", fill="black", font=font)
        draw.text((x + 6, y + cell + 20), str(shown)[:28], fill="gray", font=font)
    sheet.save(ML / "artifacts" / "predictions.jpg", quality=88)
    print(f"\n{len(paths)} images. Sheet: {ML / 'artifacts' / 'predictions.jpg'}")


if __name__ == "__main__":
    main()
