"""
Module 1: Crop Identification Service.
Uses validated crop-specific PyTorch models (Tomato active) and strictly reports
pending_model_training for the 19 cataloged vegetables without trained weights.
"""
from typing import Any, Dict, Optional
from fastapi import HTTPException
from ml.registry import get_crop_config, VEGETABLE_REGISTRY


def identify_and_validate_crop(crop_type: str) -> Dict[str, Any]:
    """Validate crop support and return canonical metadata + model readiness."""
    cfg = get_crop_config(crop_type)
    if not cfg:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported crop '{crop_type}'. Supported catalog: {', '.join(VEGETABLE_REGISTRY.keys())}.",
        )
    if cfg.get("status") != "active" or not cfg.get("supported"):
        raise HTTPException(
            status_code=422,
            detail=(
                f"Crop '{cfg['crop']}' is marked as '{cfg.get('status')}' "
                "(no validated dataset/model available yet). Tomato weights are never reused for other crops."
            ),
        )
    return {
        "cropName": cfg["crop"],
        "status": cfg["status"],
        "supported": True,
        "dataset": cfg.get("dataset"),
        "defaultModel": cfg.get("default_model"),
        "basePriceInrPerKg": cfg.get("base_price_inr_per_kg", 30.0),
    }
