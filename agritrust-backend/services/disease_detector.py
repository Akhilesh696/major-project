"""
Module 4B: Visual Disease & Spoilage Screening Service.
Combines CNN spoilage output with surface defect severity.
Explicitly states visual screening is NOT a laboratory plant pathology diagnosis.
"""
from typing import Any, Dict


def assess_visual_disease_risk(
    freshness_category: str,
    confidence_pct: float,
    defect_info: Dict[str, Any],
    visual_indicators: Dict[str, Any],
) -> Dict[str, Any]:
    """Screen for visible fungal/rot/spoilage risk from image indicators."""
    defect_pct = defect_info.get("defectAreaPct", 0.0)
    pale_pct = visual_indicators.get("paleMoldLikePct", 0.0)

    if freshness_category == "Spoiled" or defect_pct >= 12.0:
        condition = "Visible Rot / Fungal Spoilage Suspected"
        risk = "High"
    elif defect_pct >= 4.0 or pale_pct >= 25.0 or freshness_category == "Moderate":
        condition = "Surface Blemish / Early Deterioration Suspected"
        risk = "Moderate"
    else:
        condition = "No Significant Visual Disease or Defect Detected"
        risk = "Low"

    return {
        "visualScreeningResult": condition,
        "riskLevel": risk,
        "confidence": confidence_pct,
        "yoloModelStatus": "opencv_visual_screening_active (dedicated YOLO disease weights pending labeled disease dataset)",
        "disclaimer": "Visual screening only; does not confirm laboratory plant pathology or disease diagnosis.",
    }
