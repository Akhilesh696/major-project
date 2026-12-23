"""
Module 4A: Visible Physical Defect & Blemish Detector (OpenCV Contour Analysis).
Localizes dark spots/blemishes and returns bounding-box counts + severity.
"""
import base64
import io
from typing import Any, Dict, List
import cv2
import numpy as np
from PIL import Image


def detect_surface_defects(image_bytes: bytes, include_annotated: bool = True) -> Dict[str, Any]:
    """Detect visible dark blemishes/bruises on produce surface and optionally return annotated PNG."""
    pil_img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    rgb = np.array(pil_img)
    resized = cv2.resize(rgb, (224, 224))
    hsv = cv2.cvtColor(resized, cv2.COLOR_RGB2HSV)

    # Dark blemish / rot regions inside central crop area
    v = hsv[:, :, 2]
    s = hsv[:, :, 1]
    blemish_mask = ((v < 50) & (s > 20)).astype(np.uint8) * 255
    kernel = np.ones((3, 3), np.uint8)
    blemish_mask = cv2.morphologyEx(blemish_mask, cv2.MORPH_OPEN, kernel)

    contours, _ = cv2.findContours(blemish_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes: List[Dict[str, int]] = []
    annotated = resized.copy()
    defect_area = 0.0
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < 25:
            continue
        x, y, w, h = cv2.boundingRect(cnt)
        # Ignore border background corners
        if x <= 2 and y <= 2 and (w > 180 or h > 180):
            continue
        defect_area += area
        boxes.append({"x": int(x), "y": int(y), "w": int(w), "h": int(h), "area": int(area)})
        if include_annotated:
            cv2.rectangle(annotated, (x, y), (x + w, y + h), (220, 38, 38), 2)

    defect_pct = round(min(100.0, (defect_area / (224.0 * 224.0)) * 100.0), 2)
    severity = "None" if not boxes else ("Mild" if defect_pct < 4.0 else ("Moderate" if defect_pct < 12.0 else "Severe"))

    annotated_b64 = None
    if include_annotated:
        bgr = cv2.cvtColor(annotated, cv2.COLOR_RGB2BGR)
        ok, buf = cv2.imencode(".png", bgr)
        if ok:
            annotated_b64 = "data:image/png;base64," + base64.b64encode(buf.tobytes()).decode("ascii")

    return {
        "defectCount": len(boxes),
        "defectAreaPct": defect_pct,
        "defectSeverity": severity,
        "boundingBoxes": boxes[:10],
        "annotatedImageBase64": annotated_b64,
    }
