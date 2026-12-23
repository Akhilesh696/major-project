"""
Module 2: Freshness Detection & Visual Deterioration Indicators.
Combines CNN freshness probabilities with OpenCV HSV color/spoilage indicators.
"""
import io
from typing import Any, Dict
import cv2
import numpy as np
from PIL import Image


def analyze_visual_freshness_indicators(image_bytes: bytes) -> Dict[str, Any]:
    """Compute interpretable HSV color & dark-spot deterioration indicators using OpenCV."""
    pil_img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    rgb = np.array(pil_img)
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)

    h, s, v = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    total_px = float(rgb.shape[0] * rgb.shape[1]) or 1.0

    # Healthy ripe tomato hues (red/orange-red in OpenCV H: 0-15 or 165-180 with decent saturation)
    red_mask = ((h <= 15) | (h >= 165)) & (s >= 60) & (v >= 50)
    # Dark / bruised / necrotic regions (low value)
    dark_spot_mask = v < 55
    # Dull / pale / mold-like low-saturation bright regions
    pale_mask = (s < 35) & (v >= 55) & (v < 220)

    red_ratio = round(float(np.sum(red_mask) / total_px) * 100.0, 2)
    dark_spot_ratio = round(float(np.sum(dark_spot_mask) / total_px) * 100.0, 2)
    pale_ratio = round(float(np.sum(pale_mask) / total_px) * 100.0, 2)

    # Sharpness / texture focus score (Laplacian variance)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    sharpness = round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 2)

    return {
        "ripeColorCoveragePct": red_ratio,
        "darkSpotAreaPct": dark_spot_ratio,
        "paleMoldLikePct": pale_ratio,
        "textureSharpness": sharpness,
    }
