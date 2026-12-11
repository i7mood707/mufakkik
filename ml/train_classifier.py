"""Train the Mufakkik waste-type classifier (EfficientNet-B0) and export it to ONNX.

    python train_classifier.py --count     # list classes and image counts only
    python train_classifier.py             # train, evaluate, calibrate, export
"""
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import os
import random
import time
from dataclasses import dataclass
from pathlib import Path

os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import onnx
import onnxruntime as ort
import timm
import torch
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener
from sklearn.metrics import classification_report, confusion_matrix, f1_score
from torch import nn
from torch.utils.data import DataLoader, Dataset, WeightedRandomSampler
from torchvision import transforms as T

register_heif_opener()  # iPhone .heic photos

ML = Path(__file__).resolve().parent
EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".heic"}
SIZE, RESIZE = 224, 256
MEAN, STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)
SEED = 42


SOURCES = ("garbage", "palm", "piles")  # Kaggle close-ups, your own palm photos, web pile photos


@dataclass
class Item:
    path: Path
    source: str
    group: str  # photos in one group always land in the same split


def scan(data_root: Path) -> dict[str, list[Item]]:
    """Class name = the folder that directly holds the images, under garbage/, palm/ or piles/."""
    classes: dict[str, list[Item]] = {}
    seen: set[str] = set()
    skipped = 0
    authors = {}
    sources_csv = data_root / "piles" / "sources.csv"
    if sources_csv.exists():  # one photographer often uploads near-identical shots
        authors = {row["file"]: row["author"] or row["id"] for row in csv.DictReader(sources_csv.open())}
    for source in SOURCES:
        for path in sorted((data_root / source).rglob("*")):
            if (path.suffix.lower() not in EXTENSIONS or path.name.startswith(".")
                    or "_rejected" in path.parts):
                continue
            digest = hashlib.md5(path.read_bytes()).hexdigest()
            if digest in seen:  # exact duplicates would leak between splits
                skipped += 1
                continue
            seen.add(digest)
            name = path.parent.name.lower()
            if source == "palm":
                name = name if name.startswith("palm") else f"palm_{name}"
            relative = f"{path.parent.name}/{path.name}"
            group = f"author:{authors[relative]}" if source == "piles" and relative in authors else str(path)
            classes.setdefault(name, []).append(Item(path, source, group))
    if skipped:
        print(f"Skipped {skipped} exact duplicate images.")
    return dict(sorted(classes.items()))


def split(classes: dict[str, list[Item]]):
    """70/15/15 per class and source. Web pile photos are split by photographer."""
    parts = {"train": [], "val": [], "test": []}
    for label, name in enumerate(classes):
        for source in SOURCES:
            items = [item for item in classes[name] if item.source == source]
            if not items:
                continue
            groups = sorted({item.group for item in items})
            random.Random(f"{SEED}-{name}-{source}").shuffle(groups)
            if len(groups) < 3:  # too few photographers: fall back to splitting photos
                groups = [str(item.path) for item in items]
                for item in items:
                    item.group = str(item.path)
                random.Random(f"{SEED}-{name}-{source}").shuffle(groups)
            # Fill test and val up to ~15% of photos each, walking through whole groups.
            sizes = {g: 0 for g in groups}
            for item in items:
                sizes[item.group] += 1
            assignment, filled = {}, {"test": 0, "val": 0}
            for group in groups:
                for part in ("test", "val"):
                    if filled[part] < 0.15 * len(items):
                        assignment[group] = part
                        filled[part] += sizes[group]
                        break
                else:
                    assignment[group] = "train"
            for item in items:
                parts[assignment[item.group]].append((item, label))
    return parts["train"], parts["val"], parts["test"]


def load_image(path: Path) -> Image.Image:
    with Image.open(path) as image:
        return ImageOps.exif_transpose(image).convert("RGB")


class Images(Dataset):
    def __init__(self, items: list[tuple[Path, int]], transform):
        self.items, self.transform = items, transform

    def __len__(self):
        return len(self.items)

    def __getitem__(self, index):
        path, label = self.items[index]
        return self.transform(load_image(path)), label


train_transform = T.Compose([
    T.RandomResizedCrop(SIZE, scale=(0.6, 1.0)),
    T.RandomHorizontalFlip(),
    T.RandomRotation(15),
    T.ColorJitter(0.25, 0.25, 0.25, 0.03),
    T.ToTensor(),
    T.Normalize(MEAN, STD),
])
# The browser must do the same: resize the shorter side to 256, centre crop 224.
eval_transform = T.Compose([T.Resize(RESIZE), T.CenterCrop(SIZE), T.ToTensor(), T.Normalize(MEAN, STD)])


def run_epoch(model, loader, loss_fn, device, optimizer=None, scheduler=None):
    model.train(optimizer is not None)
    total, count, logits_all, labels_all = 0.0, 0, [], []
    for images, labels in loader:
        images, labels = images.to(device), labels.to(device)
        with torch.set_grad_enabled(optimizer is not None):
            logits = model(images)
            loss = loss_fn(logits, labels)
        if optimizer is not None:
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            if scheduler is not None:
                scheduler.step()
        total += loss.item() * len(labels)
        count += len(labels)
        logits_all.append(logits.detach().cpu())
        labels_all.append(labels.cpu())
    return total / count, torch.cat(logits_all), torch.cat(labels_all)


def fit_temperature(logits: torch.Tensor, labels: torch.Tensor) -> float:
    log_t = torch.zeros(1, requires_grad=True)
    optimizer = torch.optim.LBFGS([log_t], lr=0.1, max_iter=100, line_search_fn="strong_wolfe")

    def closure():
        optimizer.zero_grad()
        loss = nn.functional.cross_entropy(logits / log_t.exp(), labels)
        loss.backward()
        return loss

    optimizer.step(closure)
    return float(log_t.exp().item())


def expected_calibration_error(probs: np.ndarray, labels: np.ndarray, bins: int = 15) -> float:
    confidence, correct = probs.max(1), probs.argmax(1) == labels
    error = 0.0
    for low in np.linspace(0, 1, bins, endpoint=False):
        inside = (confidence > low) & (confidence <= low + 1 / bins)
        if inside.any():
            error += inside.mean() * abs(correct[inside].mean() - confidence[inside].mean())
    return float(error)


def pick_threshold(probs: np.ndarray, labels: np.ndarray, target: float) -> float:
    """Lowest confidence at which the accepted predictions reach the target accuracy."""
    confidence, correct = probs.max(1), probs.argmax(1) == labels
    for threshold in np.arange(0.50, 0.96, 0.01):
        accepted = confidence >= threshold
        if accepted.any() and correct[accepted].mean() >= target:
            return round(float(threshold), 2)
    return 0.95


def plot_confusion(matrix: np.ndarray, names: list[str], path: Path):
    shares = matrix / np.maximum(matrix.sum(1, keepdims=True), 1)
    side = max(6, 0.65 * len(names))
    fig, ax = plt.subplots(figsize=(side + 1, side))
    fig.colorbar(ax.imshow(shares, cmap="Greens", vmin=0, vmax=1), ax=ax, label="share of true class")
    ax.set_xticks(range(len(names)), names, rotation=45, ha="right")
    ax.set_yticks(range(len(names)), names)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("True")
    for row in range(len(names)):
        for column in range(len(names)):
            if matrix[row, column]:
                ax.text(column, row, int(matrix[row, column]), ha="center", va="center", fontsize=8,
                        color="white" if shares[row, column] > 0.5 else "black")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


class Calibrated(nn.Module):
    """Model with temperature scaling and softmax built in, so the web app can't get it wrong."""

    def __init__(self, model: nn.Module, temperature: float):
        super().__init__()
        self.model, self.temperature = model, temperature

    def forward(self, image):
        return torch.softmax(self.model(image) / self.temperature, dim=1)


def export_onnx(model: nn.Module, path: Path, samples: torch.Tensor) -> float:
    torch.onnx.export(model, samples[:1], str(path), opset_version=17, dynamo=False,
                      input_names=["image"], output_names=["probs"],
                      dynamic_axes={"image": {0: "batch"}, "probs": {0: "batch"}})
    onnx.checker.check_model(str(path))
    session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    from_onnx = session.run(None, {"image": samples.numpy()})[0]
    with torch.no_grad():
        from_torch = model(samples).numpy()
    difference = float(np.abs(from_onnx - from_torch).max())
    if difference > 1e-3 or (from_onnx.argmax(1) != from_torch.argmax(1)).any():
        raise SystemExit(f"ONNX does not match PyTorch (max difference {difference:.2e})")
    return difference


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ML / "data")
    parser.add_argument("--out", type=Path, default=ML / "artifacts")
    parser.add_argument("--count", action="store_true", help="only list classes and image counts")
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--head-epochs", type=int, default=2)
    parser.add_argument("--epochs", type=int, default=10, help="full fine-tuning epochs")
    parser.add_argument("--patience", type=int, default=3)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--target-accuracy", type=float, default=0.95,
                        help="accuracy wanted above the follow-up-question threshold")
    args = parser.parse_args()

    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)

    classes = scan(args.data)
    if not classes:
        raise SystemExit(f"No images found under {args.data}/{{{','.join(SOURCES)}}}")
    names = list(classes)
    print(f"\n{len(names)} classes:            " + "".join(f"{s:>9}" for s in SOURCES) + "    total")
    for name, items in classes.items():
        print(f"  {name:<24}" + "".join(f"{sum(i.source == s for i in items):>9}" for s in SOURCES)
              + f"{len(items):>9}")
    print(f"  {'TOTAL':<24}" + "".join(f"{sum(i.source == s for v in classes.values() for i in v):>9}"
                                       for s in SOURCES) + f"{sum(map(len, classes.values())):>9}\n")
    if args.count:
        return
    if len(names) < 2 or min(map(len, classes.values())) < 10:
        raise SystemExit("Need at least 2 classes and at least 10 images in every class.")

    train, val, test = split(classes)
    for part, rows in (("train", train), ("val", val), ("test", test)):
        print(f"{part:<6}" + "  ".join(f"{s} {sum(i.source == s for i, _ in rows)}" for s in SOURCES))
    test_p = [item.path for item, _ in test]
    test_sources = np.array([item.source for item, _ in test])
    val_sources = np.array([item.source for item, _ in val])

    # Balanced sampling: every class gets equal weight, and inside a class each source
    # (Kaggle close-ups, web piles, your photos) gets an equal share, so piles are not drowned out.
    cell_counts: dict[tuple[int, str], int] = {}
    for item, label in train:
        cell_counts[(label, item.source)] = cell_counts.get((label, item.source), 0) + 1
    sources_per_class = {label: sum(1 for (l, _) in cell_counts if l == label) for label in range(len(names))}
    sample_weights = [1 / (sources_per_class[label] * cell_counts[(label, item.source)]) for item, label in train]
    sampler = WeightedRandomSampler(sample_weights, num_samples=len(train), replacement=True,
                                    generator=torch.Generator().manual_seed(SEED))

    def loader(rows, transform, sampler=None):
        return DataLoader(Images([(item.path, label) for item, label in rows], transform),
                          batch_size=args.batch_size, sampler=sampler,
                          num_workers=args.workers, persistent_workers=args.workers > 0)

    train_loader = loader(train, train_transform, sampler)
    val_loader = loader(val, eval_transform)
    test_loader = loader(test, eval_transform)

    device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    print(f"device: {device}")
    model = timm.create_model("efficientnet_b0", pretrained=True, num_classes=len(names)).to(device)
    loss_fn = nn.CrossEntropyLoss(label_smoothing=0.05)

    def validation_score(logits, truth):
        """Mean macro-F1 over sources, so the small pile set counts as much as Kaggle."""
        predicted = logits.argmax(1).numpy()
        truth = truth.numpy()
        scores = [f1_score(truth[val_sources == s], predicted[val_sources == s], average="macro")
                  for s in SOURCES if (val_sources == s).any()]
        return float(np.mean(scores))

    best_score, best_state, stale = -1.0, None, 0
    for stage, epochs, lr in (("head", args.head_epochs, 1e-3), ("full", args.epochs, 3e-4)):
        if epochs == 0:
            continue
        for parameter in model.parameters():
            parameter.requires_grad = stage == "full"
        for parameter in model.get_classifier().parameters():
            parameter.requires_grad = True
        optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],
                                      lr=lr, weight_decay=0.01)
        scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, epochs * len(train_loader))
        for epoch in range(1, epochs + 1):
            started = time.time()
            train_loss, _, _ = run_epoch(model, train_loader, loss_fn, device, optimizer, scheduler)
            val_loss, logits, truth = run_epoch(model, val_loader, loss_fn, device)
            score = validation_score(logits, truth)
            print(f"{stage} {epoch}/{epochs}  train {train_loss:.3f}  val {val_loss:.3f}  "
                  f"val macro-F1 (mean over sources) {score:.4f}  {time.time() - started:.0f}s", flush=True)
            if score > best_score:
                best_score, best_state, stale = score, copy.deepcopy(model.state_dict()), 0
            else:
                stale += 1
                if stage == "full" and stale >= args.patience:
                    print("Early stop.")
                    break

    model.load_state_dict(best_state)
    args.out.mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": best_state, "classes": names}, args.out / "classifier.pt")

    _, val_logits, val_truth = run_epoch(model, val_loader, loss_fn, device)
    _, test_logits, test_truth = run_epoch(model, test_loader, loss_fn, device)
    temperature = fit_temperature(val_logits, val_truth)
    val_probs = torch.softmax(val_logits / temperature, 1).numpy()
    test_probs = torch.softmax(test_logits / temperature, 1).numpy()
    truth, predicted = test_truth.numpy(), test_probs.argmax(1)
    threshold = pick_threshold(val_probs, val_truth.numpy(), args.target_accuracy)

    everything = range(len(names))
    report = classification_report(truth, predicted, labels=everything, target_names=names,
                                   output_dict=True, zero_division=0)
    matrix = confusion_matrix(truth, predicted, labels=everything)
    print("\nTest set, per class (recall = share of that class identified correctly):")
    print(classification_report(truth, predicted, labels=everything, target_names=names,
                                digits=3, zero_division=0))
    plot_confusion(matrix, names, args.out / "confusion_matrix.png")
    np.savetxt(args.out / "confusion_matrix.csv", matrix, fmt="%d", delimiter=",", header=",".join(names))

    for source in SOURCES:
        mask = test_sources == source
        if mask.any():
            present = sorted(set(truth[mask]))
            print(f"\nTest set, {source} photos only ({mask.sum()}):")
            print(classification_report(truth[mask], predicted[mask], labels=present,
                                        target_names=[names[i] for i in present], digits=3, zero_division=0))

    accepted = test_probs.max(1) >= threshold
    summary = {
        "test_accuracy": float((predicted == truth).mean()),
        "test_accuracy_by_source": {s: float((predicted[test_sources == s] == truth[test_sources == s]).mean())
                                    for s in SOURCES if (test_sources == s).any()},
        "temperature": temperature,
        "ece_before": expected_calibration_error(torch.softmax(test_logits, 1).numpy(), truth),
        "ece_after": expected_calibration_error(test_probs, truth),
        "confidence_threshold": threshold,
        "share_above_threshold": float(accepted.mean()),
        "accuracy_above_threshold": float((predicted[accepted] == truth[accepted]).mean()) if accepted.any() else None,
    }

    wrapped = Calibrated(model.cpu().eval(), temperature).eval()
    samples = torch.stack([eval_transform(load_image(p)) for p in test_p[:16]])
    onnx_path = args.out / "classifier.onnx"
    summary["onnx_max_difference"] = export_onnx(wrapped, onnx_path, samples)
    summary["onnx_size_mb"] = round(onnx_path.stat().st_size / 1e6, 1)

    (args.out / "labels.json").write_text(json.dumps({
        "classes": names,
        "input": {"name": "image", "layout": "NCHW", "resize_shorter_side": RESIZE, "center_crop": SIZE,
                  "mean": MEAN, "std": STD},
        "output": {"name": "probs", "temperature_already_applied": temperature},
        "confidence_threshold": threshold,
    }, indent=2))
    (args.out / "report.json").write_text(json.dumps({"summary": summary, "per_class": report}, indent=2))
    print(json.dumps(summary, indent=2))
    print(f"\nSaved to {args.out}")


if __name__ == "__main__":
    main()
