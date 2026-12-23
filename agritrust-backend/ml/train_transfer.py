"""
Transfer-learning trainer for AgriTrust ML (MobileNetV3-Small on FGrade).
- Fixes duplicate class-imbalance weighting (uses WeightedRandomSampler ONLY, unweighted CrossEntropyLoss).
- Saves artifacts separately to tomato_transfer_classifier.pth and tomato_transfer_metadata.json.
- Never overwrites the existing tomato_classifier.pth checkpoint.
"""
import os
import json
import time
import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from torchvision import transforms
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, f1_score, classification_report, confusion_matrix

from model import TomatoTransferClassifier
from train_classifier import (
    TomatoDataset,
    collect_images_and_labels,
    make_sampler,
    train_one_epoch,
    evaluate,
)

CLASS_TO_GRADE = {
    0: "A", 1: "A", 2: "A",
    3: "B", 4: "B", 5: "B", 6: "B",
    7: "C", 8: "C", 9: "C",
}


def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    data_root = os.path.join(script_dir, "data", "fgrade", "data")
    train_dir = os.path.join(data_root, "Training_set")
    test_dir = os.path.join(data_root, "Testing_set")
    output_dir = os.path.join(script_dir, "models")
    os.makedirs(output_dir, exist_ok=True)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Device: {device}")

    norm_mean = [0.485, 0.456, 0.406]
    norm_std = [0.229, 0.224, 0.225]

    train_transform = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.RandomHorizontalFlip(),
        transforms.RandomVerticalFlip(),
        transforms.RandomRotation(15),
        transforms.ColorJitter(brightness=0.2, contrast=0.2, saturation=0.15, hue=0.03),
        transforms.ToTensor(),
        transforms.Normalize(mean=norm_mean, std=norm_std),
    ])

    val_test_transform = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize(mean=norm_mean, std=norm_std),
    ])

    train_paths, train_labels, classes, class_to_idx = collect_images_and_labels(train_dir)
    num_classes = len(classes)

    train_p, val_p, train_l, val_l = train_test_split(
        train_paths, train_labels, test_size=0.20, random_state=42, stratify=train_labels
    )
    test_paths, test_labels, _, _ = collect_images_and_labels(test_dir)
    print(f"Split: {len(train_p)} train | {len(val_p)} val | {len(test_paths)} test")

    batch_size = 32
    sampler = make_sampler(train_l, num_classes)
    train_loader = DataLoader(
        TomatoDataset(train_p, train_l, transform=train_transform),
        batch_size=batch_size, sampler=sampler, num_workers=0,
    )
    val_loader = DataLoader(
        TomatoDataset(val_p, val_l, transform=val_test_transform),
        batch_size=batch_size, shuffle=False, num_workers=0,
    )
    test_loader = DataLoader(
        TomatoDataset(test_paths, test_labels, transform=val_test_transform),
        batch_size=batch_size, shuffle=False, num_workers=0,
    )

    model = TomatoTransferClassifier(num_classes=num_classes, pretrained=True, dropout_rate=0.2).to(device)
    # Single imbalance mechanism: WeightedRandomSampler ONLY (no duplicate class weights in loss)
    criterion = nn.CrossEntropyLoss(label_smoothing=0.05)

    # Phase 1: Warmup classifier head (2 epochs)
    for param in model.backbone.features.parameters():
        param.requires_grad = False
    optimizer = torch.optim.AdamW(
        filter(lambda p: p.requires_grad, model.parameters()), lr=1e-3, weight_decay=1e-4
    )

    best_val_f1 = 0.0
    best_val_acc = 0.0
    best_weights = None
    t_start = time.time()

    print("\nPhase 1: Training classifier head (2 epochs)...")
    for epoch in range(1, 3):
        t0 = time.time()
        tr_loss, tr_acc = train_one_epoch(model, train_loader, criterion, optimizer, device)
        val_loss, val_acc, val_preds, val_targets = evaluate(model, val_loader, criterion, device)
        val_f1 = f1_score(val_targets, val_preds, average="macro", zero_division=0)
        print(
            f"Head Epoch {epoch}/2 [{time.time()-t0:.1f}s] - "
            f"Train Acc: {tr_acc*100:.2f}% | Val Acc: {val_acc*100:.2f}%, Val Macro-F1: {val_f1*100:.2f}%"
        )
        if val_f1 > best_val_f1:
            best_val_f1 = val_f1
            best_val_acc = val_acc
            best_weights = {k: v.clone() for k, v in model.state_dict().items()}

    # Phase 2: Fine-tune full network (3 epochs)
    for param in model.backbone.features.parameters():
        param.requires_grad = True
    optimizer = torch.optim.AdamW(model.parameters(), lr=3e-4, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=3)

    print("\nPhase 2: Fine-tuning full MobileNetV3-Small (3 epochs)...")
    for epoch in range(1, 4):
        t0 = time.time()
        tr_loss, tr_acc = train_one_epoch(model, train_loader, criterion, optimizer, device)
        val_loss, val_acc, val_preds, val_targets = evaluate(model, val_loader, criterion, device)
        val_f1 = f1_score(val_targets, val_preds, average="macro", zero_division=0)
        scheduler.step()
        print(
            f"FineTune Epoch {epoch}/3 [{time.time()-t0:.1f}s] - "
            f"Train Acc: {tr_acc*100:.2f}% | Val Acc: {val_acc*100:.2f}%, Val Macro-F1: {val_f1*100:.2f}%"
        )
        if val_f1 > best_val_f1:
            best_val_f1 = val_f1
            best_val_acc = val_acc
            best_weights = {k: v.clone() for k, v in model.state_dict().items()}

    print(f"\nTotal training time: {time.time()-t_start:.1f}s")
    if best_weights is not None:
        model.load_state_dict(best_weights)

    # Test evaluation on untouched Testing_set
    test_loss, test_acc, test_preds, test_targets = evaluate(model, test_loader, criterion, device)
    test_macro_f1 = f1_score(test_targets, test_preds, average="macro", zero_division=0)
    cm = confusion_matrix(test_targets, test_preds)

    grade_targets = [CLASS_TO_GRADE[t] for t in test_targets]
    grade_preds = [CLASS_TO_GRADE[p] for p in test_preds]
    grade_acc = accuracy_score(grade_targets, grade_preds)
    grade_f1 = f1_score(grade_targets, grade_preds, average="macro", zero_division=0)
    grade_cm = confusion_matrix(grade_targets, grade_preds, labels=["A", "B", "C"])

    print(f"\nTransfer Model Test Accuracy: {test_acc*100:.2f}% | Macro-F1: {test_macro_f1*100:.2f}%")
    print(f"Transfer Model Grade Accuracy: {grade_acc*100:.2f}% | Grade Macro-F1: {grade_f1*100:.2f}%")
    print("\n10-Class Classification Report:")
    print(classification_report(test_targets, test_preds, target_names=[f"Day{int(c)+1}(cls{c})" for c in classes], digits=4, zero_division=0))
    print("10-Class Confusion Matrix:")
    print(cm)
    print("\n3-Grade Classification Report:")
    print(classification_report(grade_targets, grade_preds, digits=4, zero_division=0))
    print("3-Grade Confusion Matrix (A/B/C):")
    print(grade_cm)

    ckpt_path = os.path.join(output_dir, "tomato_transfer_classifier.pth")
    torch.save({
        "model_type": "TomatoTransferClassifier(MobileNetV3-Small)",
        "model_state_dict": model.state_dict(),
        "classes": classes,
        "class_to_idx": class_to_idx,
        "num_classes": num_classes,
        "input_size": [224, 224],
        "normalization": {"mean": norm_mean, "std": norm_std},
        "best_val_accuracy": float(best_val_acc),
        "best_val_macro_f1": float(best_val_f1),
        "test_accuracy": float(test_acc),
        "test_macro_f1": float(test_macro_f1),
        "grade_accuracy": float(grade_acc),
        "grade_macro_f1": float(grade_f1),
        "epochs": 5,
    }, ckpt_path)

    meta_path = os.path.join(output_dir, "tomato_transfer_metadata.json")
    with open(meta_path, "w") as f:
        json.dump({
            "model_type": "TomatoTransferClassifier(MobileNetV3-Small)",
            "classes": classes,
            "class_to_idx": class_to_idx,
            "input_size": [224, 224],
            "best_val_accuracy": float(best_val_acc),
            "best_val_macro_f1": float(best_val_f1),
            "test_accuracy": float(test_acc),
            "test_macro_f1": float(test_macro_f1),
            "grade_accuracy": float(grade_acc),
            "grade_macro_f1": float(grade_f1),
            "epochs": 5,
            "batch_size": batch_size,
            "device": str(device),
            "imbalance_fix": "weighted_random_sampler_only (removed duplicate loss class_weights)",
            "loss": "CrossEntropyLoss(label_smoothing=0.05)",
            "note": "Saved separately without overwriting tomato_classifier.pth.",
        }, f, indent=2)

    print(f"\nSaved transfer checkpoint to: {ckpt_path}")
    print(f"Saved transfer metadata to:   {meta_path}")


if __name__ == "__main__":
    main()
