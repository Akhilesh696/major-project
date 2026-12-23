"""
Evaluate the existing tomato_classifier.pth checkpoint on the held-out Testing_set.
Produces: accuracy, macro-F1, per-class precision/recall, confusion matrix.
Does NOT modify any model files.
"""
import os
import json
import torch
import numpy as np
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms
from PIL import Image
from sklearn.metrics import (
    classification_report,
    accuracy_score,
    f1_score,
    confusion_matrix,
)

from model import TomatoClassifierCNN


class TomatoDataset(Dataset):
    def __init__(self, file_paths, labels, transform=None):
        self.file_paths = file_paths
        self.labels = labels
        self.transform = transform

    def __len__(self):
        return len(self.file_paths)

    def __getitem__(self, idx):
        image = Image.open(self.file_paths[idx]).convert("RGB")
        label = self.labels[idx]
        if self.transform:
            image = self.transform(image)
        return image, label


def collect_images_and_labels(data_dir):
    classes = sorted(
        [d for d in os.listdir(data_dir) if os.path.isdir(os.path.join(data_dir, d))]
    )
    class_to_idx = {c: i for i, c in enumerate(classes)}
    paths, labels = [], []
    for c in classes:
        cdir = os.path.join(data_dir, c)
        for f in sorted(os.listdir(cdir)):
            if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                paths.append(os.path.join(cdir, f))
                labels.append(class_to_idx[c])
    return paths, labels, classes


# Grade mapping used by the FastAPI endpoint
CLASS_TO_GRADE = {
    0: "A", 1: "A", 2: "A",
    3: "B", 4: "B", 5: "B", 6: "B",
    7: "C", 8: "C", 9: "C",
}


def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    test_dir = os.path.join(script_dir, "data", "fgrade", "data", "Testing_set")
    ckpt_path = os.path.join(script_dir, "models", "tomato_classifier.pth")

    if not os.path.exists(ckpt_path):
        print(f"ERROR: Checkpoint not found at {ckpt_path}")
        return

    device = torch.device("cpu")
    print(f"Device: {device}")

    # Load checkpoint
    ckpt = torch.load(ckpt_path, map_location=device, weights_only=False)
    num_classes = ckpt.get("num_classes", 10)
    classes = ckpt.get("classes", [str(i) for i in range(num_classes)])
    norm = ckpt.get("normalization", {"mean": [0.485, 0.456, 0.406], "std": [0.229, 0.224, 0.225]})

    model = TomatoClassifierCNN(num_classes=num_classes)
    model.load_state_dict(ckpt["model_state_dict"])
    model.to(device)
    model.eval()
    print(f"Loaded checkpoint: {num_classes} classes, val_acc={ckpt.get('best_val_accuracy', '?'):.4f}")

    # Load test data
    test_paths, test_labels, test_classes = collect_images_and_labels(test_dir)
    print(f"Test set: {len(test_paths)} images, {len(test_classes)} classes")

    transform = transforms.Compose([
        transforms.Resize((128, 128)),
        transforms.ToTensor(),
        transforms.Normalize(mean=norm["mean"], std=norm["std"]),
    ])
    dataset = TomatoDataset(test_paths, test_labels, transform=transform)
    loader = DataLoader(dataset, batch_size=32, shuffle=False, num_workers=0)

    # Inference
    all_preds, all_targets = [], []
    with torch.no_grad():
        for images, labels in loader:
            images = images.to(device)
            outputs = model(images)
            _, preds = outputs.max(1)
            all_preds.extend(preds.cpu().tolist())
            all_targets.extend(labels.tolist())

    # === 10-CLASS METRICS ===
    acc = accuracy_score(all_targets, all_preds)
    macro_f1 = f1_score(all_targets, all_preds, average="macro")
    cm = confusion_matrix(all_targets, all_preds)

    print("\n" + "=" * 60)
    print("BASELINE: 10-CLASS EVALUATION (existing checkpoint)")
    print("=" * 60)
    print(f"Accuracy:  {acc * 100:.2f}%")
    print(f"Macro-F1:  {macro_f1 * 100:.2f}%")
    print("\nPer-class Classification Report:")
    print(classification_report(
        all_targets, all_preds,
        target_names=[f"Day{int(c)+1}(cls{c})" for c in classes],
        digits=4
    ))
    print("Confusion Matrix (rows=true, cols=pred):")
    print(cm)

    # === GRADE-LEVEL (A/B/C) METRICS ===
    grade_targets = [CLASS_TO_GRADE[t] for t in all_targets]
    grade_preds = [CLASS_TO_GRADE[p] for p in all_preds]
    grade_acc = accuracy_score(grade_targets, grade_preds)
    grade_f1 = f1_score(grade_targets, grade_preds, average="macro")

    print("\n" + "=" * 60)
    print("BASELINE: 3-GRADE (A/B/C) EVALUATION (from 10-class preds)")
    print("=" * 60)
    print(f"Grade Accuracy:  {grade_acc * 100:.2f}%")
    print(f"Grade Macro-F1:  {grade_f1 * 100:.2f}%")
    print("\nGrade Classification Report:")
    print(classification_report(grade_targets, grade_preds, digits=4))
    print("Grade Confusion Matrix:")
    print(confusion_matrix(grade_targets, grade_preds, labels=["A", "B", "C"]))


if __name__ == "__main__":
    main()
