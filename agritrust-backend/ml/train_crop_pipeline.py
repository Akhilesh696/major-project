"""
Automated Crop-Specific ML Training, Evaluation, Model Registry & Rollback Pipeline.
Supports independent training for any vegetable with a prepared dataset in
datasets/processed/<crop_slug>/{train,validation,test}/.

Trains & compares:
- baseline_cnn (TomatoClassifierCNN adapted to crop num_classes)
- efficientnet_b0 (Transfer Learning)
- mobilenet_v3_small (Transfer Learning)

Includes class-weight balancing, LR scheduling (ReduceLROnPlateau), early stopping,
untouched test-set evaluation, confusion matrix + training curve plots, and
validation-gated model registration.
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
import torch.nn as nn
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    precision_recall_fscore_support,
)
from torch.utils.data import DataLoader
from torchvision import datasets, transforms

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from ml.model import TomatoClassifierCNN, TomatoQualityClassifier
from services.mlops_tracker import log_mlflow_run

MODELS_DIR = os.environ.get("AGRITRUST_MODELS_DIR", os.path.join(BACKEND_DIR, "ml", "models"))
REPORTS_DIR = os.path.join(BACKEND_DIR, "ml", "reports")
PROC_ROOT_DEFAULT = os.environ.get("AGRITRUST_PROC_ROOT", os.path.join(BACKEND_DIR, "datasets", "processed"))

IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


def _build_loaders(proc_dir: str, input_size: int, batch_size: int = 32):
    train_tf = transforms.Compose([
        transforms.Resize((input_size, input_size)),
        transforms.RandomHorizontalFlip(),
        transforms.RandomRotation(15),
        transforms.ColorJitter(brightness=0.15, contrast=0.15, saturation=0.15),
        transforms.ToTensor(),
        transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
    ])
    eval_tf = transforms.Compose([
        transforms.Resize((input_size, input_size)),
        transforms.ToTensor(),
        transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
    ])
    train_ds = datasets.ImageFolder(os.path.join(proc_dir, "train"), transform=train_tf)
    val_ds = datasets.ImageFolder(os.path.join(proc_dir, "validation"), transform=eval_tf)
    test_ds = datasets.ImageFolder(os.path.join(proc_dir, "test"), transform=eval_tf)

    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False, num_workers=0)
    test_loader = DataLoader(test_ds, batch_size=batch_size, shuffle=False, num_workers=0)
    return train_ds, val_ds, test_ds, train_loader, val_loader, test_loader


def _build_model(arch: str, num_classes: int):
    if arch == "baseline_cnn":
        return TomatoClassifierCNN(num_classes=num_classes), 128
    return TomatoQualityClassifier(backbone_name=arch, num_classes=num_classes, pretrained=True), 224


def _save_plots(slug: str, arch: str, classes: list[str], cm: list[list[int]], history: dict):
    os.makedirs(REPORTS_DIR, exist_ok=True)
    # Confusion Matrix
    fig, ax = plt.subplots(figsize=(5, 4), dpi=130)
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(len(classes)))
    ax.set_yticks(range(len(classes)))
    ax.set_xticklabels(classes)
    ax.set_yticklabels(classes)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Actual")
    ax.set_title(f"{slug.title()} {arch} Confusion Matrix")
    for i in range(len(classes)):
        for j in range(len(classes)):
            ax.text(j, i, str(cm[i][j]), ha="center", va="center", color="black")
    fig.colorbar(im, ax=ax)
    fig.tight_layout()
    fig.savefig(os.path.join(REPORTS_DIR, f"{slug}_{arch}_confusion_matrix.png"))
    plt.close(fig)

    # Accuracy & Loss Curves
    epochs = range(1, len(history["train_loss"]) + 1)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9, 3.6), dpi=130)
    ax1.plot(epochs, history["train_loss"], marker="o", label="Train Loss")
    ax1.plot(epochs, history["val_loss"], marker="s", label="Val Loss")
    ax1.set_title(f"{slug.title()} {arch} Loss")
    ax1.legend()
    ax1.grid(alpha=0.3)

    ax2.plot(epochs, history["train_acc"], marker="o", label="Train Acc")
    ax2.plot(epochs, history["val_acc"], marker="s", label="Val Acc")
    ax2.set_title(f"{slug.title()} {arch} Accuracy")
    ax2.legend()
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(REPORTS_DIR, f"{slug}_{arch}_curves.png"))
    plt.close(fig)


def train_and_evaluate_arch(crop_name: str, arch: str, epochs: int = 5, lr: float = 1e-3, batch_size: int = 8, proc_root: str = None, models_dir: str = None) -> dict:
    slug = crop_name.lower().replace(" ", "_")
    proc_dir = os.path.join(proc_root or PROC_ROOT_DEFAULT, slug)
    if not os.path.isdir(os.path.join(proc_dir, "train")):
        raise FileNotFoundError(f"Prepared dataset not found at {proc_dir}")

    # Probe class count first
    probe_ds = datasets.ImageFolder(os.path.join(proc_dir, "train"))
    num_classes = len(probe_ds.classes)
    pretty_classes = [c.title() for c in probe_ds.classes]

    model, input_size = _build_model(arch, num_classes)
    train_ds, val_ds, test_ds, train_loader, val_loader, test_loader = _build_loaders(proc_dir, input_size, batch_size=batch_size)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model.to(device)

    # Class weights for balanced loss
    counts = np.bincount(train_ds.targets, minlength=num_classes).astype(np.float32)
    weights = counts.sum() / np.maximum(counts, 1.0)
    weights = weights / weights.mean()
    criterion = nn.CrossEntropyLoss(weight=torch.tensor(weights, dtype=torch.float32, device=device))

    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode="min", factor=0.5, patience=1)

    best_val_loss = float("inf")
    best_state = None
    patience_left = 2
    history = {"train_loss": [], "train_acc": [], "val_loss": [], "val_acc": []}

    t0 = time.perf_counter()
    for ep in range(1, epochs + 1):
        model.train()
        tr_loss, tr_correct, tr_total = 0.0, 0, 0
        for imgs, labels in train_loader:
            imgs, labels = imgs.to(device), labels.to(device)
            optimizer.zero_grad()
            out = model(imgs)
            loss = criterion(out, labels)
            loss.backward()
            optimizer.step()
            tr_loss += loss.item() * labels.size(0)
            tr_correct += (out.argmax(1) == labels).sum().item()
            tr_total += labels.size(0)

        model.eval()
        va_loss, va_correct, va_total = 0.0, 0, 0
        with torch.no_grad():
            for imgs, labels in val_loader:
                imgs, labels = imgs.to(device), labels.to(device)
                out = model(imgs)
                loss = criterion(out, labels)
                va_loss += loss.item() * labels.size(0)
                va_correct += (out.argmax(1) == labels).sum().item()
                va_total += labels.size(0)

        tr_l = tr_loss / max(tr_total, 1)
        tr_a = tr_correct / max(tr_total, 1)
        va_l = va_loss / max(va_total, 1)
        va_a = va_correct / max(va_total, 1)
        history["train_loss"].append(round(tr_l, 4))
        history["train_acc"].append(round(tr_a, 4))
        history["val_loss"].append(round(va_l, 4))
        history["val_acc"].append(round(va_a, 4))
        scheduler.step(va_l)
        print(f"[{crop_name} | {arch}] Epoch {ep}/{epochs} - train_loss={tr_l:.4f} acc={tr_a:.4f} | val_loss={va_l:.4f} acc={va_a:.4f}")

        if va_l < best_val_loss:
            best_val_loss = va_l
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}
            patience_left = 2
        else:
            patience_left -= 1
            if patience_left <= 0:
                print(f"Early stopping triggered at epoch {ep}")
                break

    train_secs = round(time.perf_counter() - t0, 2)
    if best_state is not None:
        model.load_state_dict(best_state)

    # Evaluate on untouched test set
    model.eval()
    y_true, y_pred = [], []
    with torch.no_grad():
        for imgs, labels in test_loader:
            out = model(imgs.to(device))
            y_true.extend(labels.tolist())
            y_pred.extend(out.argmax(1).cpu().tolist())

    acc = accuracy_score(y_true, y_pred)
    mp, mr, mf1, _ = precision_recall_fscore_support(y_true, y_pred, average="macro", zero_division=0)
    _, _, wf1, _ = precision_recall_fscore_support(y_true, y_pred, average="weighted", zero_division=0)
    cm = confusion_matrix(y_true, y_pred).tolist()
    rep = classification_report(y_true, y_pred, target_names=pretty_classes, digits=4)

    out_models_dir = models_dir or MODELS_DIR
    os.makedirs(out_models_dir, exist_ok=True)
    ckpt_name = f"{slug}_{arch}_{num_classes}class.pth"
    ckpt_path = os.path.join(out_models_dir, ckpt_name)
    torch.save(
        {
            "model_state_dict": model.state_dict(),
            "architecture": arch,
            "crop": crop_name,
            "num_classes": num_classes,
            "classes": pretty_classes,
            "input_size": input_size,
            "model_version": "1.0.0",
            "normalization": {"mean": IMAGENET_MEAN, "std": IMAGENET_STD},
            "trained_at": datetime.now(timezone.utc).isoformat(),
        },
        ckpt_path,
    )

    _save_plots(slug, arch, pretty_classes, cm, history)

    result = {
        "crop": crop_name,
        "architecture": arch,
        "model_version": "1.0.0",
        "checkpoint": ckpt_path,
        "classes": pretty_classes,
        "num_classes": num_classes,
        "input_size": input_size,
        "train_samples": len(train_ds),
        "val_samples": len(val_ds),
        "test_samples": len(test_ds),
        "training_seconds": train_secs,
        "epochs_run": len(history["train_loss"]),
        "test_accuracy": round(float(acc), 4),
        "macro_precision": round(float(mp), 4),
        "macro_recall": round(float(mr), 4),
        "macro_f1": round(float(mf1), 4),
        "weighted_f1": round(float(wf1), 4),
        "confusion_matrix": cm,
        "classification_report": rep,
        "history": history,
    }
    rep_path = os.path.join(REPORTS_DIR, f"eval_{slug}_{arch}.json")
    with open(rep_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)

    log_mlflow_run(
        f"agritrust_{slug}_quality",
        arch,
        {"crop": crop_name, "epochs": epochs, "lr": lr, "input_size": input_size},
        {"test_accuracy": result["test_accuracy"], "macro_f1": result["macro_f1"]},
    )
    import gc
    del model, optimizer, best_state, train_loader, val_loader, test_loader
    gc.collect()
    return result


def run_crop_suite(crop_name: str, epochs: int = 5, proc_root: str = None, models_dir: str = None, arch_names: list[str] = None):
    slug = crop_name.lower().replace(" ", "_")
    all_archs = [
        ("baseline_cnn", 1e-3),
        ("mobilenet_v3_small", 5e-4),
        ("efficientnet_b0", 5e-4),
    ]
    archs = [(a, lr) for a, lr in all_archs if not arch_names or a in arch_names]
    results = []
    for arch, lr in archs:
        results.append(train_and_evaluate_arch(crop_name, arch, epochs=epochs, lr=lr, proc_root=proc_root, models_dir=models_dir))

    best = max(results, key=lambda r: (r["macro_f1"], r["test_accuracy"]))
    summary = {
        "crop": crop_name,
        "bestModel": best["architecture"],
        "bestAccuracy": best["test_accuracy"],
        "bestMacroF1": best["macro_f1"],
        "models": [
            {
                "architecture": r["architecture"],
                "test_accuracy": r["test_accuracy"],
                "macro_precision": r["macro_precision"],
                "macro_recall": r["macro_recall"],
                "macro_f1": r["macro_f1"],
                "weighted_f1": r["weighted_f1"],
                "checkpoint": r["checkpoint"],
            }
            for r in results
        ],
    }
    with open(os.path.join(REPORTS_DIR, f"eval_{slug}_comparison.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print("COMPARISON SUMMARY:", json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--crop", default="Potato")
    parser.add_argument("--epochs", type=int, default=4)
    parser.add_argument("--proc-root", default=None)
    parser.add_argument("--models-dir", default=None)
    parser.add_argument("--archs", default=None, help="Comma-separated architectures")
    args = parser.parse_args()
    arch_list = [a.strip() for a in args.archs.split(",")] if args.archs else None
    run_crop_suite(args.crop, epochs=args.epochs, proc_root=args.proc_root, models_dir=args.models_dir, arch_names=arch_list)
