"""
Step 2: Compare all trained Tomato models on the exact same untouched Testing_set (1,275 images)
and generate datasets/reports/ML_MODEL_COMPARISON.md.
"""
import os
import json
import torch
from torch.utils.data import DataLoader
from torchvision import transforms
from sklearn.metrics import (
    accuracy_score, precision_score, recall_score, f1_score,
    classification_report, confusion_matrix,
)

from model import TomatoClassifierCNN, TomatoQualityClassifier
from train_classifier import TomatoDataset, collect_images_and_labels

QUALITY_CLASSES = ["Fresh", "Moderate", "Spoiled"]
RAW_TO_Q_IDX = {0: 0, 1: 0, 2: 0, 3: 1, 4: 1, 5: 1, 6: 1, 7: 2, 8: 2, 9: 2}


def eval_model(name, ckpt_path, arch_type, img_size, test_paths, q_targets):
    if not os.path.exists(ckpt_path):
        return None
    ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    norm = ckpt.get("normalization", {"mean": [0.485, 0.456, 0.406], "std": [0.229, 0.224, 0.225]})

    if arch_type == "baseline_10":
        model = TomatoClassifierCNN(num_classes=ckpt.get("num_classes", 10))
    else:
        model = TomatoQualityClassifier(backbone_name=arch_type, num_classes=3, pretrained=False)
    model.load_state_dict(ckpt["model_state_dict"])
    model.eval()

    tf = transforms.Compose([
        transforms.Resize((img_size, img_size)),
        transforms.ToTensor(),
        transforms.Normalize(mean=norm["mean"], std=norm["std"]),
    ])
    loader = DataLoader(TomatoDataset(test_paths, q_targets, tf), batch_size=32, shuffle=False, num_workers=0)

    preds = []
    with torch.no_grad():
        for imgs, _ in loader:
            _, p = model(imgs).max(1)
            if arch_type == "baseline_10":
                preds.extend([RAW_TO_Q_IDX[x] for x in p.cpu().tolist()])
            else:
                preds.extend(p.cpu().tolist())

    acc = accuracy_score(q_targets, preds)
    prec = precision_score(q_targets, preds, average="macro", zero_division=0)
    rec = recall_score(q_targets, preds, average="macro", zero_division=0)
    mf1 = f1_score(q_targets, preds, average="macro", zero_division=0)
    wf1 = f1_score(q_targets, preds, average="weighted", zero_division=0)
    cm = confusion_matrix(q_targets, preds)
    rep = classification_report(q_targets, preds, target_names=QUALITY_CLASSES, digits=4, zero_division=0)
    return {
        "name": name, "acc": acc, "prec": prec, "rec": rec,
        "macro_f1": mf1, "weighted_f1": wf1, "cm": cm.tolist(), "report": rep,
    }


def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    backend_dir = os.path.dirname(script_dir)
    models_dir = os.path.join(script_dir, "models")
    test_dir = os.path.join(script_dir, "data", "fgrade", "data", "Testing_set")
    out_md = os.path.join(backend_dir, "datasets", "reports", "ML_MODEL_COMPARISON.md")

    test_paths, raw_labels, _, _ = collect_images_and_labels(test_dir)
    q_targets = [RAW_TO_Q_IDX[l] for l in raw_labels]

    candidates = [
        ("Baseline TomatoClassifierCNN (128x128)", os.path.join(models_dir, "tomato_classifier.pth"), "baseline_10", 128),
        ("MobileNetV3-Small 3-Class (224x224)", os.path.join(models_dir, "tomato_mobilenet_v3_small_3class.pth"), "mobilenet_v3_small", 224),
        ("EfficientNetB0 3-Class (224x224)", os.path.join(models_dir, "tomato_efficientnet_b0_3class.pth"), "efficientnet_b0", 224),
        ("ResNet50 3-Class (224x224)", os.path.join(models_dir, "tomato_resnet50_3class.pth"), "resnet50", 224),
    ]

    results = []
    for label, path, arch, sz in candidates:
        res = eval_model(label, path, arch, sz, test_paths, q_targets)
        if res:
            results.append(res)
            print(f"{label}: Acc={res['acc']*100:.2f}%, Macro-F1={res['macro_f1']*100:.2f}%, Weighted-F1={res['weighted_f1']*100:.2f}%")

    best = max(results, key=lambda r: r["macro_f1"]) if results else None

    lines = [
        "# Tomato Quality Grading — Model Comparison Report\n",
        f"Evaluated on the untouched `Testing_set` (**{len(test_paths)}** images across `Fresh`, `Moderate`, `Spoiled`).\n",
        "| Model | Accuracy | Macro Precision | Macro Recall | Macro F1 | Weighted F1 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for r in results:
        lines.append(
            f"| {r['name']} | {r['acc']*100:.2f}% | {r['prec']*100:.2f}% | "
            f"{r['rec']*100:.2f}% | {r['macro_f1']*100:.2f}% | {r['weighted_f1']*100:.2f}% |"
        )
    if best:
        lines.append(f"\n## Recommended Model\n**{best['name']}** (highest Macro-F1: **{best['macro_f1']*100:.2f}%**, Accuracy: **{best['acc']*100:.2f}%**).\n")
    for r in results:
        lines.append(f"\n### {r['name']}\n```\n{r['report']}\nConfusion Matrix (Fresh, Moderate, Spoiled):\n{r['cm']}\n```\n")

    os.makedirs(os.path.dirname(out_md), exist_ok=True)
    with open(out_md, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"Saved comparison report to {out_md}")


if __name__ == "__main__":
    main()
