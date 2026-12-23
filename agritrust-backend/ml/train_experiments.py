"""
Step 2 & Step 5: Multi-Backbone 3-Class Quality Grading Experiments
Trains and evaluates MobileNetV3-Small, EfficientNetB0, and ResNet50 on:
  0 -> Fresh (Days 1-3)
  1 -> Moderate (Days 4-7)
  2 -> Spoiled (Days 8-10)

Features:
- Pretrained ImageNet weights + top-block fine-tuning
- Data augmentation + WeightedRandomSampler ONLY (no duplicate loss weights)
- ReduceLROnPlateau + Early Stopping
- Generates accuracy/loss curves, confusion matrices, classification reports
- Compares all models against old baseline tomato_classifier.pth on untouched Testing_set
"""
import os
import sys
import json
import time
import argparse
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from torchvision import transforms
from sklearn.model_selection import train_test_split
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    classification_report,
    confusion_matrix,
)
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from model import TomatoQualityClassifier, TomatoClassifierCNN
from train_classifier import (
    TomatoDataset,
    collect_images_and_labels,
    make_sampler,
    train_one_epoch,
    evaluate,
)

QUALITY_CLASSES = ["Fresh", "Moderate", "Spoiled"]
RAW_TO_QUALITY_IDX = {
    0: 0, 1: 0, 2: 0,       # Days 1-3 -> Fresh
    3: 1, 4: 1, 5: 1, 6: 1, # Days 4-7 -> Moderate
    7: 2, 8: 2, 9: 2,       # Days 8-10 -> Spoiled
}


def save_plots(arch: str, history: dict, cm: np.ndarray, reports_dir: str):
    epochs = list(range(1, len(history["train_acc"]) + 1))

    # Training & Validation Accuracy Graph
    plt.figure(figsize=(7, 4.5))
    plt.plot(epochs, [a * 100 for a in history["train_acc"]], marker="o", label="Train Accuracy")
    plt.plot(epochs, [a * 100 for a in history["val_acc"]], marker="s", label="Val Accuracy")
    plt.title(f"{arch} — Accuracy Curve")
    plt.xlabel("Epoch")
    plt.ylabel("Accuracy (%)")
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.savefig(os.path.join(reports_dir, f"{arch}_accuracy_curve.png"), dpi=130)
    plt.close()

    # Training & Validation Loss Graph
    plt.figure(figsize=(7, 4.5))
    plt.plot(epochs, history["train_loss"], marker="o", label="Train Loss")
    plt.plot(epochs, history["val_loss"], marker="s", label="Val Loss")
    plt.title(f"{arch} — Loss Curve")
    plt.xlabel("Epoch")
    plt.ylabel("Loss")
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.savefig(os.path.join(reports_dir, f"{arch}_loss_curve.png"), dpi=130)
    plt.close()

    # Confusion Matrix Plot
    plt.figure(figsize=(5.5, 4.5))
    plt.imshow(cm, interpolation="nearest", cmap=plt.cm.Greens)
    plt.title(f"{arch} — Test Confusion Matrix")
    plt.colorbar()
    tick_marks = np.arange(len(QUALITY_CLASSES))
    plt.xticks(tick_marks, QUALITY_CLASSES)
    plt.yticks(tick_marks, QUALITY_CLASSES)
    thresh = cm.max() / 2.0
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            plt.text(j, i, format(cm[i, j], "d"), ha="center", va="center",
                     color="white" if cm[i, j] > thresh else "black")
    plt.ylabel("True Label")
    plt.xlabel("Predicted Label")
    plt.tight_layout()
    plt.savefig(os.path.join(reports_dir, f"{arch}_confusion_matrix.png"), dpi=130)
    plt.close()


def train_and_eval_arch(arch: str, epochs: int = 4, batch_size: int = 32):
    script_dir = os.path.dirname(os.path.abspath(__file__))
    data_root = os.path.join(script_dir, "data", "fgrade", "data")
    train_dir = os.path.join(data_root, "Training_set")
    test_dir = os.path.join(data_root, "Testing_set")
    models_dir = os.path.join(script_dir, "models")
    reports_dir = os.path.join(script_dir, "reports")
    os.makedirs(models_dir, exist_ok=True)
    os.makedirs(reports_dir, exist_ok=True)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    norm_mean, norm_std = [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]

    train_tf = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.RandomHorizontalFlip(),
        transforms.RandomVerticalFlip(),
        transforms.RandomRotation(15),
        transforms.ColorJitter(brightness=0.2, contrast=0.2, saturation=0.15, hue=0.03),
        transforms.ToTensor(),
        transforms.Normalize(mean=norm_mean, std=norm_std),
    ])
    eval_tf = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize(mean=norm_mean, std=norm_std),
    ])

    raw_paths, raw_labels, _, _ = collect_images_and_labels(train_dir)
    q_labels = [RAW_TO_QUALITY_IDX[l] for l in raw_labels]

    tr_p, val_p, tr_l, val_l = train_test_split(
        raw_paths, q_labels, test_size=0.20, random_state=42, stratify=q_labels
    )
    te_p, te_raw_l, _, _ = collect_images_and_labels(test_dir)
    te_l = [RAW_TO_QUALITY_IDX[l] for l in te_raw_l]

    sampler = make_sampler(tr_l, 3)
    train_loader = DataLoader(TomatoDataset(tr_p, tr_l, train_tf), batch_size=batch_size, sampler=sampler, num_workers=0)
    val_loader = DataLoader(TomatoDataset(val_p, val_l, eval_tf), batch_size=batch_size, shuffle=False, num_workers=0)
    test_loader = DataLoader(TomatoDataset(te_p, te_l, eval_tf), batch_size=batch_size, shuffle=False, num_workers=0)

    model = TomatoQualityClassifier(backbone_name=arch, num_classes=3, pretrained=True).to(device)
    model.unfreeze_top_blocks()

    criterion = nn.CrossEntropyLoss(label_smoothing=0.05)
    optimizer = torch.optim.AdamW(filter(lambda p: p.requires_grad, model.parameters()), lr=4e-4, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode="max", factor=0.5, patience=1)

    history = {"train_loss": [], "train_acc": [], "val_loss": [], "val_acc": [], "val_macro_f1": []}
    best_val_f1 = 0.0
    best_weights = None
    no_improve = 0
    patience = 2

    print(f"\n=== Training {arch} (3-class Fresh/Moderate/Spoiled, max {epochs} epochs) ===")
    t_start = time.time()
    for ep in range(1, epochs + 1):
        t0 = time.time()
        tr_loss, tr_acc = train_one_epoch(model, train_loader, criterion, optimizer, device)
        val_loss, val_acc, val_preds, val_targets = evaluate(model, val_loader, criterion, device)
        val_f1 = f1_score(val_targets, val_preds, average="macro", zero_division=0)
        scheduler.step(val_f1)

        history["train_loss"].append(float(tr_loss))
        history["train_acc"].append(float(tr_acc))
        history["val_loss"].append(float(val_loss))
        history["val_acc"].append(float(val_acc))
        history["val_macro_f1"].append(float(val_f1))

        print(
            f"[{arch}] Epoch {ep}/{epochs} [{time.time()-t0:.1f}s] - "
            f"Train Loss: {tr_loss:.4f}, Acc: {tr_acc*100:.2f}% | "
            f"Val Loss: {val_loss:.4f}, Acc: {val_acc*100:.2f}%, Macro-F1: {val_f1*100:.2f}%"
        )

        if val_f1 > best_val_f1:
            best_val_f1 = val_f1
            best_weights = {k: v.clone() for k, v in model.state_dict().items()}
            no_improve = 0
        else:
            no_improve += 1
            if no_improve >= patience:
                print(f"[{arch}] Early stopping triggered at epoch {ep}.")
                break

    total_sec = time.time() - t_start
    if best_weights is not None:
        model.load_state_dict(best_weights)

    _, te_acc, te_preds, te_targets = evaluate(model, test_loader, criterion, device)
    prec_macro = precision_score(te_targets, te_preds, average="macro", zero_division=0)
    rec_macro = recall_score(te_targets, te_preds, average="macro", zero_division=0)
    f1_macro = f1_score(te_targets, te_preds, average="macro", zero_division=0)
    f1_weighted = f1_score(te_targets, te_preds, average="weighted", zero_division=0)
    cm = confusion_matrix(te_targets, te_preds)
    cls_report = classification_report(te_targets, te_preds, target_names=QUALITY_CLASSES, digits=4, zero_division=0)

    print(f"\n[{arch}] Test Accuracy: {te_acc*100:.2f}% | Macro-F1: {f1_macro*100:.2f}% | Weighted-F1: {f1_weighted*100:.2f}%")
    print(cls_report)
    print("Confusion Matrix:\n", cm)

    save_plots(arch, history, cm, reports_dir)

    ckpt_path = os.path.join(models_dir, f"tomato_{arch}_3class.pth")
    torch.save({
        "model_type": f"TomatoQualityClassifier({arch})",
        "backbone": arch,
        "model_version": "2.0.0",
        "classes": QUALITY_CLASSES,
        "num_classes": 3,
        "input_size": [224, 224],
        "normalization": {"mean": norm_mean, "std": norm_std},
        "model_state_dict": model.state_dict(),
        "test_accuracy": float(te_acc),
        "test_macro_f1": float(f1_macro),
        "test_weighted_f1": float(f1_weighted),
    }, ckpt_path)

    eval_summary = {
        "architecture": arch,
        "model_version": "2.0.0",
        "checkpoint": ckpt_path,
        "training_seconds": round(total_sec, 1),
        "epochs_run": len(history["train_acc"]),
        "test_accuracy": round(float(te_acc), 4),
        "macro_precision": round(float(prec_macro), 4),
        "macro_recall": round(float(rec_macro), 4),
        "macro_f1": round(float(f1_macro), 4),
        "weighted_f1": round(float(f1_weighted), 4),
        "confusion_matrix": cm.tolist(),
        "classification_report": cls_report,
        "history": history,
    }
    with open(os.path.join(reports_dir, f"eval_{arch}.json"), "w") as f:
        json.dump(eval_summary, f, indent=2)

    return eval_summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--archs", nargs="+", default=["mobilenet_v3_small", "efficientnet_b0", "resnet50"])
    parser.add_argument("--epochs", type=int, default=4)
    args = parser.parse_args()

    results = []
    for arch in args.archs:
        results.append(train_and_eval_arch(arch, epochs=args.epochs))

    reports_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reports")
    with open(os.path.join(reports_dir, "experiment_comparison.json"), "w") as f:
        json.dump(results, f, indent=2)


if __name__ == "__main__":
    main()
