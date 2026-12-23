import os
import torch
from torchvision import transforms
from PIL import Image

from model import TomatoClassifierCNN


def test_single_prediction():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    checkpoint_path = os.path.join(script_dir, "models", "tomato_classifier.pth")

    if not os.path.exists(checkpoint_path):
        print(f"Checkpoint not found at: {checkpoint_path}")
        return False

    # 1. Load checkpoint
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    checkpoint = torch.load(checkpoint_path, map_location=device, weights_only=False)

    num_classes = checkpoint.get("num_classes", 10)
    classes = checkpoint.get("classes", [str(i) for i in range(10)])
    norm = checkpoint.get("normalization", {"mean": [0.485, 0.456, 0.406], "std": [0.229, 0.224, 0.225]})

    model = TomatoClassifierCNN(num_classes=num_classes)
    model.load_state_dict(checkpoint["model_state_dict"])
    model.to(device)
    model.eval()

    print(f"Loaded model successfully on device: {device}")
    print(f"Trained classes ({len(classes)}): {classes}")
    print(f"Best Val Accuracy: {checkpoint.get('best_val_accuracy', 0.0)*100:.2f}%")
    print(f"Test Accuracy: {checkpoint.get('test_accuracy', 0.0)*100:.2f}%")

    # 2. Pick a sample image from Testing_set
    test_dir = os.path.join(script_dir, "data", "fgrade", "data", "Testing_set")
    sample_img_path = None
    true_label = None

    # Pick an image from class 0
    class_0_dir = os.path.join(test_dir, "0")
    if os.path.exists(class_0_dir) and os.listdir(class_0_dir):
        sample_img_path = os.path.join(class_0_dir, os.listdir(class_0_dir)[0])
        true_label = "0"
    else:
        # Fallback to any class
        for c in os.listdir(test_dir):
            c_dir = os.path.join(test_dir, c)
            if os.path.isdir(c_dir) and os.listdir(c_dir):
                sample_img_path = os.path.join(c_dir, os.listdir(c_dir)[0])
                true_label = c
                break

    if not sample_img_path:
        print("No test image found in Testing_set.")
        return False

    print(f"\nEvaluating test sample: {sample_img_path}")
    print(f"True Class Label: {true_label}")

    transform = transforms.Compose([
        transforms.Resize((128, 128)),
        transforms.ToTensor(),
        transforms.Normalize(mean=norm["mean"], std=norm["std"]),
    ])

    image = Image.open(sample_img_path).convert("RGB")
    tensor = transform(image).unsqueeze(0).to(device)

    with torch.no_grad():
        output = model(tensor)
        probs = torch.softmax(output, dim=1)
        conf, pred_idx = probs.max(1)

    predicted_class = classes[pred_idx.item()]
    confidence_pct = conf.item() * 100.0

    print(f"Predicted Class Label: {predicted_class}")
    print(f"Confidence: {confidence_pct:.2f}%")
    print(f"All Class Probabilities: {[round(p, 4) for p in probs.squeeze().cpu().tolist()]}")
    print("Inference test SUCCESSFUL.")
    return True


if __name__ == "__main__":
    test_single_prediction()
