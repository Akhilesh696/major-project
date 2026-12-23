import os
import json
import time
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset, WeightedRandomSampler
from torchvision import transforms
from PIL import Image
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score, f1_score, confusion_matrix
import numpy as np

from model import TomatoClassifierCNN


class TomatoDataset(Dataset):
    """Dataset for loading image paths with given transform."""
    def __init__(self, file_paths, labels, transform=None):
        self.file_paths = file_paths
        self.labels = labels
        self.transform = transform

    def __len__(self):
        return len(self.file_paths)

    def __getitem__(self, idx):
        path = self.file_paths[idx]
        image = Image.open(path).convert("RGB")
        label = self.labels[idx]
        if self.transform:
            image = self.transform(image)
        return image, label


def collect_images_and_labels(data_dir):
    """Scan directory containing class subfolders 0..9."""
    classes = sorted([d for d in os.listdir(data_dir) if os.path.isdir(os.path.join(data_dir, d))])
    class_to_idx = {cls_name: i for i, cls_name in enumerate(classes)}

    file_paths = []
    labels = []
    for cls_name in classes:
        cls_dir = os.path.join(data_dir, cls_name)
        for fname in sorted(os.listdir(cls_dir)):
            if fname.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
                file_paths.append(os.path.join(cls_dir, fname))
                labels.append(class_to_idx[cls_name])

    return file_paths, labels, classes, class_to_idx


def make_class_weights(labels, num_classes, device):
    """
    Compute inverse-frequency class weights for CrossEntropyLoss.
    Weight_i = total_samples / (num_classes * count_i)
    """
    counts = np.bincount(labels, minlength=num_classes).astype(np.float32)
    total = counts.sum()
    weights = total / (num_classes * counts)
    # Guard against zero-count classes
    weights = np.where(counts == 0, 0.0, weights)
    return torch.tensor(weights, dtype=torch.float32).to(device)


def make_sampler(labels, num_classes):
    """
    WeightedRandomSampler: over-samples minority classes so each
    class is seen roughly equally within an epoch.
    """
    counts = np.bincount(labels, minlength=num_classes).astype(np.float32)
    counts = np.where(counts == 0, 1.0, counts)  # avoid div-by-zero
    class_weights = 1.0 / counts
    sample_weights = [class_weights[lbl] for lbl in labels]
    sample_weights = torch.tensor(sample_weights, dtype=torch.float32)
    return WeightedRandomSampler(
        weights=sample_weights,
        num_samples=len(sample_weights),
        replacement=True,
    )


def train_one_epoch(model, loader, criterion, optimizer, device):
    model.train()
    running_loss = 0.0
    correct = 0
    total = 0
    for images, labels in loader:
        images, labels = images.to(device), labels.to(device)
        optimizer.zero_grad()
        outputs = model(images)
        loss = criterion(outputs, labels)
        loss.backward()
        optimizer.step()

        running_loss += loss.item() * images.size(0)
        _, preds = outputs.max(1)
        correct += (preds == labels).sum().item()
        total += labels.size(0)

    epoch_loss = running_loss / total
    epoch_acc = correct / total
    return epoch_loss, epoch_acc


@torch.no_grad()
def evaluate(model, loader, criterion, device):
    model.eval()
    running_loss = 0.0
    all_preds = []
    all_targets = []
    for images, labels in loader:
        images, labels = images.to(device), labels.to(device)
        outputs = model(images)
        if criterion is not None:
            loss = criterion(outputs, labels)
            running_loss += loss.item() * images.size(0)
        _, preds = outputs.max(1)
        all_preds.extend(preds.cpu().tolist())
        all_targets.extend(labels.cpu().tolist())

    total = len(all_targets)
    epoch_loss = (running_loss / total) if criterion is not None else 0.0
    epoch_acc = accuracy_score(all_targets, all_preds)
    return epoch_loss, epoch_acc, all_preds, all_targets


def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    data_root = os.path.join(script_dir, "data", "fgrade", "data")
    train_dir = os.path.join(data_root, "Training_set")
    test_dir = os.path.join(data_root, "Testing_set")
    output_dir = os.path.join(script_dir, "models")
    os.makedirs(output_dir, exist_ok=True)

    print(f"Data root: {data_root}")
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Using device: {device}")

    # ------------------------------------------------------------------ #
    # Transforms — stronger augmentation for minority class generalisation
    # ------------------------------------------------------------------ #
    train_transform = transforms.Compose([
        transforms.Resize((128, 128)),
        transforms.RandomHorizontalFlip(),
        transforms.RandomVerticalFlip(),
        transforms.RandomRotation(20),
        transforms.ColorJitter(brightness=0.3, contrast=0.3, saturation=0.2, hue=0.05),
        transforms.RandomGrayscale(p=0.05),
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
    ])

    val_test_transform = transforms.Compose([
        transforms.Resize((128, 128)),
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
    ])

    # 1. Load Training_set files
    train_paths, train_labels, classes, class_to_idx = collect_images_and_labels(train_dir)
    num_classes = len(classes)
    print(f"Found {len(train_paths)} total images across {num_classes} classes in Training_set.")

    # Show class distribution
    counts = np.bincount(train_labels, minlength=num_classes)
    print("Training class distribution:")
    for i, c in enumerate(classes):
        print(f"  Class {c}: {counts[i]} images")

    # 2. Stratified train/val split (80% train, 20% val)
    train_p, val_p, train_l, val_l = train_test_split(
        train_paths, train_labels, test_size=0.20, random_state=42, stratify=train_labels
    )
    print(f"\nStratified split: {len(train_p)} train images, {len(val_p)} val images.")

    # 3. Load Testing_set files (never seen during training)
    test_paths, test_labels, test_classes, _ = collect_images_and_labels(test_dir)
    print(f"Found {len(test_paths)} test images across {len(test_classes)} classes in Testing_set.")

    # Check for data leakage (filename overlap between train split and test)
    train_basenames = set(os.path.basename(p) for p in train_p)
    test_basenames = set(os.path.basename(p) for p in test_paths)
    overlap = train_basenames & test_basenames
    if overlap:
        print(f"WARNING: {len(overlap)} filenames overlap between train split and test set!")
    else:
        print("Data leakage check PASSED: no filename overlap between train and test sets.")

    # ------------------------------------------------------------------ #
    # Datasets and DataLoaders
    # ------------------------------------------------------------------ #
    train_dataset = TomatoDataset(train_p, train_l, transform=train_transform)
    val_dataset   = TomatoDataset(val_p,   val_l,   transform=val_test_transform)
    test_dataset  = TomatoDataset(test_paths, test_labels, transform=val_test_transform)

    batch_size  = 32
    num_workers = 0  # Safe for Windows subprocess handling

    # Use WeightedRandomSampler on the train split to balance class exposure
    sampler = make_sampler(train_l, num_classes)
    train_loader = DataLoader(
        train_dataset, batch_size=batch_size,
        sampler=sampler, num_workers=num_workers
    )
    val_loader  = DataLoader(val_dataset,  batch_size=batch_size, shuffle=False, num_workers=num_workers)
    test_loader = DataLoader(test_dataset, batch_size=batch_size, shuffle=False, num_workers=num_workers)

    # ------------------------------------------------------------------ #
    # Model, Loss (class-weighted), Optimizer, Scheduler
    # ------------------------------------------------------------------ #
    model = TomatoClassifierCNN(num_classes=num_classes, dropout_rate=0.3).to(device)

    # Class-weighted loss addresses imbalance even beyond what the sampler provides
    class_weights = make_class_weights(train_l, num_classes, device)
    print(f"\nClass weights (inv-freq): {class_weights.cpu().numpy().round(3)}")
    criterion = nn.CrossEntropyLoss(weight=class_weights)

    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3, weight_decay=1e-4)
    # ReduceLROnPlateau monitors val macro-F1 and reduces LR when it plateaus
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, mode="max", factor=0.5, patience=3
    )

    epochs       = 20
    best_val_f1  = 0.0
    best_val_acc = 0.0
    best_model_weights = None

    print(f"\nStarting training ({epochs} epochs) with class-weighted loss + balanced sampler …")
    start_time = time.time()

    for epoch in range(1, epochs + 1):
        t0 = time.time()
        train_loss, train_acc = train_one_epoch(model, train_loader, criterion, optimizer, device)
        val_loss, val_acc, val_preds, val_targets = evaluate(model, val_loader, criterion, device)
        val_macro_f1 = f1_score(val_targets, val_preds, average="macro", zero_division=0)
        scheduler.step(val_macro_f1)
        elapsed = time.time() - t0

        print(
            f"Epoch {epoch:02d}/{epochs:02d} [{elapsed:.1f}s] - "
            f"Train Loss: {train_loss:.4f}, Train Acc: {train_acc*100:.2f}% | "
            f"Val Loss: {val_loss:.4f}, Val Acc: {val_acc*100:.2f}%, Val Macro-F1: {val_macro_f1*100:.2f}%"
        )

        # Save best checkpoint by val macro-F1 (not raw accuracy)
        if val_macro_f1 > best_val_f1:
            best_val_f1  = val_macro_f1
            best_val_acc = val_acc
            best_model_weights = {k: v.clone() for k, v in model.state_dict().items()}

    total_time = time.time() - start_time
    print(f"\nTraining completed in {total_time:.1f}s.")
    print(f"Best Val Acc: {best_val_acc*100:.2f}%  |  Best Val Macro-F1: {best_val_f1*100:.2f}%")

    # Load best weights for final test evaluation
    if best_model_weights is not None:
        model.load_state_dict(best_model_weights)

    # ------------------------------------------------------------------ #
    # 4. Final Evaluation on Testing_set (unseen data)
    # ------------------------------------------------------------------ #
    print("\nEvaluating best checkpoint on Testing_set (unseen data)…")
    test_loss, test_acc, test_preds, test_targets = evaluate(model, test_loader, criterion, device)
    test_macro_f1 = f1_score(test_targets, test_preds, average="macro", zero_division=0)
    cm = confusion_matrix(test_targets, test_preds)

    print(f"Test Loss:     {test_loss:.4f}")
    print(f"Test Accuracy: {test_acc*100:.2f}%")
    print(f"Test Macro-F1: {test_macro_f1*100:.2f}%")

    target_names = [f"Day{int(c)+1}(cls{c})" for c in classes]
    report = classification_report(
        test_targets, test_preds,
        target_names=target_names,
        digits=4,
        zero_division=0,
    )
    print("\nClassification Report on Testing_set:")
    print(report)
    print("Confusion Matrix (rows=true, cols=pred):")
    print(cm)

    # Grade-level (A/B/C) evaluation
    CLASS_TO_GRADE = {
        0: "A", 1: "A", 2: "A",
        3: "B", 4: "B", 5: "B", 6: "B",
        7: "C", 8: "C", 9: "C",
    }
    grade_targets = [CLASS_TO_GRADE[t] for t in test_targets]
    grade_preds   = [CLASS_TO_GRADE[p] for p in test_preds]
    grade_acc  = accuracy_score(grade_targets, grade_preds)
    grade_f1   = f1_score(grade_targets, grade_preds, average="macro", zero_division=0)
    grade_cm   = confusion_matrix(grade_targets, grade_preds, labels=["A", "B", "C"])
    grade_report = classification_report(grade_targets, grade_preds, zero_division=0, digits=4)

    print("\n" + "=" * 60)
    print("3-GRADE (A/B/C) EVALUATION")
    print("=" * 60)
    print(f"Grade Accuracy:  {grade_acc*100:.2f}%")
    print(f"Grade Macro-F1:  {grade_f1*100:.2f}%")
    print(grade_report)
    print("Grade Confusion Matrix (rows=true A/B/C, cols=pred A/B/C):")
    print(grade_cm)

    # ------------------------------------------------------------------ #
    # 5. Save model checkpoint and metadata (only after validating results)
    # ------------------------------------------------------------------ #
    checkpoint_path = os.path.join(output_dir, "tomato_classifier.pth")
    checkpoint = {
        "model_state_dict": model.state_dict(),
        "classes":          classes,
        "class_to_idx":     class_to_idx,
        "num_classes":      num_classes,
        "input_size":       [128, 128],
        "normalization": {
            "mean": [0.485, 0.456, 0.406],
            "std":  [0.229, 0.224, 0.225]
        },
        "best_val_accuracy": float(best_val_acc),
        "best_val_macro_f1": float(best_val_f1),
        "test_accuracy":     float(test_acc),
        "test_macro_f1":     float(test_macro_f1),
        "epochs":            epochs,
    }
    torch.save(checkpoint, checkpoint_path)
    print(f"\nSaved model checkpoint to: {checkpoint_path}")

    metadata_path = os.path.join(output_dir, "model_metadata.json")
    metadata = {
        "model_type":        "TomatoClassifierCNN",
        "classes":           classes,
        "class_to_idx":      class_to_idx,
        "best_val_accuracy": float(best_val_acc),
        "best_val_macro_f1": float(best_val_f1),
        "test_accuracy":     float(test_acc),
        "test_macro_f1":     float(test_macro_f1),
        "grade_accuracy":    float(grade_acc),
        "grade_macro_f1":    float(grade_f1),
        "epochs":            epochs,
        "batch_size":        batch_size,
        "device":            str(device),
        "imbalance_fix":     "class_weighted_loss + weighted_random_sampler",
        "augmentation":      "RandomHFlip, RandomVFlip, Rotation20, ColorJitter, RandomGrayscale",
        "scheduler":         "ReduceLROnPlateau(mode=max, factor=0.5, patience=3)",
        "note":              "Best checkpoint selected by val macro-F1, not raw accuracy.",
    }
    with open(metadata_path, "w") as f:
        json.dump(metadata, f, indent=2)
    print(f"Saved metadata to: {metadata_path}")


if __name__ == "__main__":
    main()
