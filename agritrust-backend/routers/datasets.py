"""
Datasets Router — /api/datasets
Provides Dataset Validation Dashboard & Model Training Readiness APIs
reading from datasets/metadata/dataset_catalog.json.
"""
import os
import json
from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/api/datasets", tags=["datasets"])

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATALOG_PATH = os.path.join(BACKEND_DIR, "datasets", "metadata", "dataset_catalog.json")


def _load_catalog() -> dict:
    if not os.path.exists(CATALOG_PATH):
        raise HTTPException(
            status_code=503,
            detail="Dataset catalog not generated yet. Run datasets/dataset_pipeline.py first.",
        )
    with open(CATALOG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


@router.get("/summary")
def get_datasets_summary():
    """Aggregate dataset validation dashboard metrics across all 20 vegetables."""
    data = _load_catalog()
    vegs = data.get("vegetables", [])
    supported = sum(1 for v in vegs if v.get("supported"))
    pending = len(vegs) - supported
    total_images = sum(v.get("totalImages", 0) for v in vegs)
    total_dups = sum(v.get("duplicateCount", 0) for v in vegs)
    total_invalid = sum(v.get("invalidImageCount", 0) for v in vegs)

    return {
        "generatedAt": data.get("generatedAt"),
        "totalVegetables": len(vegs),
        "supportedDatasets": supported,
        "pendingDatasets": pending,
        "totalImageCount": total_images,
        "duplicateCount": total_dups,
        "invalidImageCount": total_invalid,
        "imagesPerCrop": [
            {
                "crop": v["crop"],
                "slug": v["slug"],
                "totalImages": v.get("totalImages", 0),
                "status": v.get("preprocessingStatus"),
                "trainingReadiness": v.get("trainingReadiness"),
                "supported": v.get("supported", False),
            }
            for v in vegs
        ],
    }


@router.get("/catalog")
def get_datasets_catalog():
    """Full 20-vegetable dataset catalog with sources, licenses, and readiness flags."""
    return _load_catalog()


@router.get("/{crop_slug}")
def get_dataset_detail(crop_slug: str):
    """Detailed validation and training-readiness report for a single vegetable."""
    data = _load_catalog()
    slug_norm = crop_slug.strip().lower()
    for v in data.get("vegetables", []):
        if v.get("slug") == slug_norm or v.get("crop", "").lower() == slug_norm:
            return v
    raise HTTPException(status_code=404, detail=f"Vegetable '{crop_slug}' not found in catalog")
