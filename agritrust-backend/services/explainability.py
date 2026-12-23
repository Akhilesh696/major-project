"""
Module 10: Explainable AI (Grad-CAM for PyTorch Images + SHAP for Tabular Models).
"""
import base64
import io
from typing import Any, Dict, List, Optional

import cv2
import numpy as np
import torch
from PIL import Image
from torchvision import transforms


def _find_last_conv_layer(model: torch.nn.Module) -> Optional[torch.nn.Module]:
    last_conv = None
    for module in model.modules():
        if isinstance(module, torch.nn.Conv2d):
            last_conv = module
    return last_conv


def generate_gradcam(
    model: torch.nn.Module,
    image_bytes: bytes,
    norm: Dict[str, List[float]],
    input_size: int = 224,
    device: Optional[torch.device] = None,
) -> Dict[str, Any]:
    """Generate Grad-CAM saliency heatmap overlay for a PyTorch image classifier."""
    target_layer = _find_last_conv_layer(model)
    if target_layer is None:
        return {"available": False, "reason": "No Conv2d layer found in model."}

    activations = []
    gradients = []

    def fwd_hook(_m, _inp, out):
        activations.append(out.detach())

    def bwd_hook(_m, _gin, gout):
        gradients.append(gout[0].detach())

    h1 = target_layer.register_forward_hook(fwd_hook)
    h2 = target_layer.register_full_backward_hook(bwd_hook)
    try:
        pil_img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        tf = transforms.Compose([
            transforms.Resize((input_size, input_size)),
            transforms.ToTensor(),
            transforms.Normalize(mean=norm["mean"], std=norm["std"]),
        ])
        dev = device or torch.device("cpu")
        x = tf(pil_img).unsqueeze(0).to(dev)
        x.requires_grad_(True)

        model.zero_grad()
        logits = model(x)
        pred_idx = int(logits.argmax(dim=1).item())
        score = logits[0, pred_idx]
        score.backward()

        act = activations[0][0]      # (C, H, W)
        grad = gradients[0][0]       # (C, H, W)
        weights = grad.mean(dim=(1, 2), keepdim=True)
        cam = torch.relu((weights * act).sum(dim=0)).cpu().numpy()
        if cam.max() > cam.min():
            cam = (cam - cam.min()) / (cam.max() - cam.min())
        else:
            cam = np.zeros_like(cam)

        cam_resized = cv2.resize(cam, (input_size, input_size))
        heatmap = cv2.applyColorMap(np.uint8(255 * cam_resized), cv2.COLORMAP_JET)
        orig_bgr = cv2.cvtColor(np.array(pil_img.resize((input_size, input_size))), cv2.COLOR_RGB2BGR)
        overlay = cv2.addWeighted(orig_bgr, 0.58, heatmap, 0.42, 0)
        ok, buf = cv2.imencode(".png", overlay)
        b64 = "data:image/png;base64," + base64.b64encode(buf.tobytes()).decode("ascii") if ok else None

        return {
            "available": True,
            "method": "Grad-CAM",
            "predictedClassIndex": pred_idx,
            "heatmapOverlayBase64": b64,
            "limitations": "Grad-CAM highlights spatial regions most influential to the CNN decision; it is an interpretability aid, not a guarantee.",
        }
    finally:
        h1.remove()
        h2.remove()


def explain_tabular_shap(model: Any, X_row: np.ndarray, feature_names: List[str]) -> List[Dict[str, Any]]:
    """Compute SHAP feature attributions for a single tabular prediction row."""
    try:
        import shap
        explainer = shap.TreeExplainer(model)
        sv = explainer.shap_values(X_row)
        vals = sv[0] if isinstance(sv, list) else sv
        row_vals = np.asarray(vals).reshape(-1)
        items = [
            {
                "feature": feature_names[i],
                "shapValue": round(float(row_vals[i]), 4),
                "impact": "positive" if row_vals[i] >= 0 else "negative",
            }
            for i in range(min(len(feature_names), len(row_vals)))
        ]
        items.sort(key=lambda x: abs(x["shapValue"]), reverse=True)
        return items
    except Exception:
        # Fallback to model feature_importances_ if explainer unavailable for a specific estimator
        if hasattr(model, "feature_importances_"):
            imp = model.feature_importances_
            items = [
                {"feature": feature_names[i], "importance": round(float(imp[i]), 4)}
                for i in range(min(len(feature_names), len(imp)))
            ]
            items.sort(key=lambda x: x["importance"], reverse=True)
            return items
        return []
