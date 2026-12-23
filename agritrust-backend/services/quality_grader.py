"""
Module 3: Crop-Specific Quality Grading Service (Grade A, B, C, Unacceptable).
Integrates CNN freshness prediction with OpenCV defect severity and quality indicators.
"""
from typing import Any, Dict
from ml.registry import QUALITY_TO_GRADE


def compute_quality_grade(
    freshness_category: str,
    confidence_pct: float,
    defect_info: Dict[str, Any],
) -> Dict[str, Any]:
    """Assign Grade A / B / C / Unacceptable from freshness class + visible defect severity."""
    base_grade = QUALITY_TO_GRADE.get(freshness_category, "B")
    defect_sev = defect_info.get("defectSeverity", "None")
    defect_pct = defect_info.get("defectAreaPct", 0.0)

    if freshness_category == "Spoiled" and (defect_pct >= 15.0 or confidence_pct >= 80.0):
        final_grade = "Unacceptable" if defect_pct >= 15.0 else "C"
    elif base_grade == "A" and defect_sev in ("Moderate", "Severe"):
        final_grade = "B"
    else:
        final_grade = base_grade

    return {
        "qualityCategory": freshness_category,
        "qualityGrade": final_grade,
        "baseModelGrade": base_grade,
        "defectSeverity": defect_sev,
        "gradingRuleApplied": "CNN freshness + OpenCV blemish area threshold",
    }
