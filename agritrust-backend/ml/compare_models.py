"""
Compare old baseline TomatoClassifierCNN (tomato_classifier.pth)
against new transfer-learning TomatoTransferClassifier (tomato_transfer_classifier.pth)
on the exact same untouched Testing_set.
"""
import os
import torch
from torch.utils.data import DataLoader
from torchvision import transforms
from sklearn.metrics import accuracy_score, f1_score, classification_report, confusion_matrix

from model import TomatoClassifierCNN, TomatoTransferClassifier
from train_classifier import TomatoDataset, collect_images_and_labels

CLASS_TO_GRADE = {
    0: "A", 1: "A", 2: "A",
    3: "B", 4: "B", 5: "B", 6: "B",
    7: "C", 8: "C", 9: "C",
}


def eval_checkpoint(ckpt_path, model_cls, img_size, test_paths, test_labels, classes):
    device = torch.device("cpu")
    ckpt = torch.load(ckpt_path, map_location=device, weights_only=False)
    num_classes = ckpt.get("num_classes", 10)
    norm = ckpt.get("normalization", {"mean": [0.485, 0.456, 0.406], "std": [0.229, 0.224, 0.225]})

    if model_cls is TomatoTransferClassifier:
        model = TomatoTransferClassifier(num_classes=num_classes, pretrained=False)
    else:
        model = TomatoClassifierCNN(num_classes=num_classes)
    model.load_state_dict(ckpt["model_state_dict"])
    model.eval()

    transform = transforms.Compose([
        transforms.Resize((img_size, img_size)),
        transforms.ToTensor(),
        transforms.Normalize(mean=norm["mean"], std=norm["std"]),
    ])
    loader = DataLoader(TomatoDataset(test_paths, test_labels, transform=transform), batch_size=32, shuffle=False, num_workers=0)

    preds, targets = [], []
    with torch.no_grad():
        for imgs, lbls in loader:
            out = model(imgs)
            _, p = out.max(1)
            preds.extend(p.cpu().tolist())
            targets.extend(lbls.tolist())

    acc = accuracy_score(targets, preds)
    macro_f1 = f1_score(targets, preds, average="macro", zero_division=0)
    cm = confusion_matrix(targets, preds)

    g_targets = [CLASS_TO_GRADE[t] for t in targets]
    g_preds = [CLASS_TO_GRADE[p] for p in preds]
    g_acc = accuracy_score(g_targets, g_preds)
    g_f1 = f1_score(g_targets, g_preds, average="macro", zero_division=0)
    g_cm = confusion_matrix(g_targets, g_preds, labels=["A", "B", "C"])

    return {
        "acc": acc, "macro_f1": macro_f1, "cm": cm,
        "grade_acc": g_acc, "grade_f1": g_f1, "grade_cm": g_cm,
        "report_10": classification_report(targets, preds, target_names=[f"Day{int(c)+1}(cls{c})" for c in classes], digits=4, zero_division=0),
        "report_3": classification_report(g_targets, g_preds, digits=4, zero_division=0),
    }


def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    test_dir = os.path.join(script_dir, "data", "fgrade", "data", "Testing_set")
    old_ckpt = os.path.join(script_dir, "models", "tomato_classifier.pth")
    new_ckpt = os.path.join(script_dir, "models", "tomato_transfer_classifier.pth")

    test_paths, test_labels, classes, _ = collect_images_and_labels(test_dir)
    print(f"Untouched Testing_set: {len(test_paths)} images, {len(classes)} classes")

    old_res = eval_checkpoint(old_ckpt, TomatoClassifierCNN, 128, test_paths, test_labels, classes)
    new_res = eval_checkpoint(new_ckpt, TomatoTransferClassifier, 224, test_paths, test_labels, classes)

    print("\n" + "=" * 68)
    print("SIDE-BY-SIDE COMPARISON ON UNTOUCHED TESTING_SET (1,275 IMAGES)")
    print("=" * 68)
    print(f"Old CNN (128x128)      -> 10-Class Acc: {old_res['acc']*100:6.2f}% | Macro-F1: {old_res['macro_f1']*100:6.2f}% | 3-Grade Acc: {old_res['grade_acc']*100:6.2f}% | Grade F1: {old_res['grade_f1']*100:6.2f}%")
    print(f"New Transfer (224x224) -> 10-Class Acc: {new_res['acc']*100:6.2f}% | Macro-F1: {new_res['macro_f1']*100:6.2f}% | 3-Grade Acc: {new_res['grade_acc']*100:6.2f}% | Grade F1: {new_res['grade_f1']*100:6.2f}%")
    print("\n--- NEW TRANSFER MODEL: 10-CLASS REPORT ---")
    print(new_res["report_10"])
    print("--- NEW TRANSFER MODEL: 10-CLASS CONFUSION MATRIX ---")
    print(new_res["cm"])
    print("\n--- NEW TRANSFER MODEL: 3-GRADE (A/B/C) REPORT ---")
    print(new_res["report_3"])
    print("--- NEW TRANSFER MODEL: 3-GRADE CONFUSION MATRIX (A/B/C) ---")
    print(new_res["grade_cm"])


if __name__ == "__main__":
    main()
