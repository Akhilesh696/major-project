"""
ML router — Multi-Vegetable Quality Grading & Model Registry API
- GET  /api/ml/crops       : List all 20 registered vegetables & model status
- GET  /api/ml/predictions : Prediction history from SQLite ml_predictions table
- POST /api/ml/analyze     : Quality grading (Fresh / Moderate / Spoiled) + Grade (A / B / C)
"""
import io
import os
import time
import uuid
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Query, Depends
from PIL import Image
import torch
from torchvision import transforms

from database import get_connection
from ml.model import TomatoClassifierCNN, TomatoTransferClassifier, TomatoQualityClassifier
from ml.registry import (
    LOW_CONFIDENCE_THRESHOLD,
    QUALITY_TO_GRADE,
    GRADE_PRICE_MULTIPLIERS,
    get_crop_config,
    list_registry_summary,
)
from routers.auth import require_role
from services.anomaly_detector import run_anomaly_scan
from services.crop_classifier import identify_and_validate_crop
from services.crop_recommender import recommend_crops_for_farmer
from services.defect_detector import detect_surface_defects
from services.demand_forecaster import forecast_crop_demand
from services.disease_detector import assess_visual_disease_risk
from services.explainability import generate_gradcam
from services.freshness_detector import analyze_visual_freshness_indicators
from services.mlops_tracker import detect_market_price_drift, get_prediction_monitoring_stats
from services.model_registry import get_model_performance_summary, sync_model_registry_db, validate_and_select_model
from services.price_forecaster import forecast_prices
from services.price_predictor import predict_crop_price
from services.quality_grader import compute_quality_grade

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/ml", tags=["ml"])

ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp", "image/jpg"}
MAX_SIZE = 10 * 1024 * 1024  # 10 MB

# Legacy 10-class to 3-category/grade mapping (for backward-compatible 10-class checkpoints)
CLASS10_TO_QUALITY = {
    "0": "Fresh", "1": "Fresh", "2": "Fresh",
    "3": "Moderate", "4": "Moderate", "5": "Moderate", "6": "Moderate",
    "7": "Spoiled", "8": "Spoiled", "9": "Spoiled",
}

# Cache loaded models by checkpoint path
_MODEL_CACHE: dict[str, dict] = {}


def _get_device() -> torch.device:
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def _load_model_entry(model_meta: dict) -> dict:
    """Load and cache a model checkpoint by its registry metadata."""
    ckpt_path = model_meta["checkpoint"]
    if ckpt_path in _MODEL_CACHE:
        return _MODEL_CACHE[ckpt_path]

    if not os.path.exists(ckpt_path):
        raise HTTPException(
            status_code=503,
            detail=f"Model artifact not found at {ckpt_path}",
        )

    device = _get_device()
    ckpt = torch.load(ckpt_path, map_location=device, weights_only=False)
    arch = model_meta["architecture"]
    num_classes = ckpt.get("num_classes", model_meta["num_classes"])
    classes = ckpt.get("classes", [str(i) for i in range(num_classes)])
    norm = ckpt.get("normalization", {"mean": [0.485, 0.456, 0.406], "std": [0.229, 0.224, 0.225]})
    input_size = model_meta.get("input_size", 224)

    if arch in TomatoQualityClassifier.SUPPORTED_BACKBONES:
        model = TomatoQualityClassifier(backbone_name=arch, num_classes=num_classes, pretrained=False)
    elif arch == "transfer_10class":
        model = TomatoTransferClassifier(num_classes=num_classes, pretrained=False)
    else:
        model = TomatoClassifierCNN(num_classes=num_classes)

    model.load_state_dict(ckpt["model_state_dict"])
    model.to(device)
    model.eval()

    entry = {
        "model": model,
        "device": device,
        "classes": classes,
        "norm": norm,
        "input_size": input_size,
        "arch": arch,
        "model_name": model_meta["model_name"],
        "model_version": str(ckpt.get("model_version", model_meta["model_version"])),
    }
    _MODEL_CACHE[ckpt_path] = entry
    logger.info("Loaded ML model %s (%s) on %s", entry["model_name"], entry["model_version"], device)
    return entry


def _resolve_model_for_crop(crop_cfg: dict, requested_model: Optional[str] = None) -> dict:
    models_map = crop_cfg.get("models", {})
    if requested_model:
        if requested_model not in models_map:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown model '{requested_model}' for {crop_cfg['crop']}. Available: {list(models_map.keys())}",
            )
        meta = models_map[requested_model]
        if not os.path.exists(meta["checkpoint"]):
            raise HTTPException(
                status_code=503,
                detail=f"Requested model '{requested_model}' has not been trained yet.",
            )
        return meta

    # Pick default or first available trained checkpoint for this crop
    default_key = crop_cfg.get("default_model")
    order = ([default_key] if default_key else []) + [k for k in models_map if k != default_key]
    for key in order:
        meta = models_map.get(key)
        if meta and os.path.exists(meta["checkpoint"]):
            return meta

    raise HTTPException(
        status_code=503,
        detail=f"No trained model checkpoint available for {crop_cfg['crop']}.",
    )


def estimate_demo_price(base_price: float, grade: str) -> tuple[float, str, str]:
    multiplier = GRADE_PRICE_MULTIPLIERS.get(grade, 1.0)
    estimated_price = round(base_price * multiplier, 2)
    return estimated_price, "INR/kg", "Rule-based demo estimate (not live market feed)"


def _save_prediction_record(record: dict):
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO ml_predictions
              (predictionId, batchId, cropName, qualityCategory, qualityGrade,
               confidence, predictedPrice, modelName, modelVersion, lowConfidence, predictionDate)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["analysisId"],
                record.get("batchId"),
                record["predictedCrop"],
                record["qualityCategory"],
                record["qualityGrade"],
                record["confidence"],
                record["predictedPrice"],
                record["modelName"],
                record["modelVersion"],
                1 if record["lowConfidenceWarning"] else 0,
                record["predictionTimestamp"],
            ),
        )
        conn.commit()
    except Exception as exc:
        logger.warning("Failed to persist ML prediction record: %s", exc)
    finally:
        conn.close()


def _run_ensemble_tta(image: Image.Image, crop_cfg: dict) -> tuple[str, float, str, str]:
    """
    Weighted soft-voting ensemble with horizontal-flip Test-Time Augmentation (TTA)
    across ResNet50 (0.45), EfficientNetB0 (0.40), and MobileNetV3-Small (0.15).
    """
    specs = [
        ("resnet50", 0.45),
        ("efficientnet_b0", 0.40),
        ("mobilenet_v3_small", 0.15),
    ]
    models_map = crop_cfg.get("models", {})
    loaded_members = []
    for key, weight in specs:
        meta = models_map.get(key)
        if meta and os.path.exists(meta["checkpoint"]):
            loaded_members.append((weight, _load_model_entry(meta)))
    if not loaded_members:
        raise HTTPException(status_code=503, detail="No ensemble checkpoints available.")

    classes = ["Fresh", "Moderate", "Spoiled"]
    norm = loaded_members[0][1]["norm"]
    input_size = loaded_members[0][1]["input_size"]
    tf_orig = transforms.Compose([
        transforms.Resize((input_size, input_size)),
        transforms.ToTensor(),
        transforms.Normalize(mean=norm["mean"], std=norm["std"]),
    ])
    tf_flip = transforms.Compose([
        transforms.Resize((input_size, input_size)),
        transforms.RandomHorizontalFlip(p=1.0),
        transforms.ToTensor(),
        transforms.Normalize(mean=norm["mean"], std=norm["std"]),
    ])
    batch = torch.cat([tf_orig(image).unsqueeze(0), tf_flip(image).unsqueeze(0)], dim=0)

    ens_probs = None
    total_w = 0.0
    with torch.no_grad():
        for weight, entry in loaded_members:
            logits = entry["model"](batch.to(entry["device"]))
            probs = torch.softmax(logits, dim=1).mean(dim=0)
            cls_idx = [entry["classes"].index(c) for c in classes]
            aligned = probs[cls_idx]
            ens_probs = aligned * weight if ens_probs is None else ens_probs + aligned * weight
            total_w += weight
    ens_probs = ens_probs / max(total_w, 1e-6)
    conf_val, pred_idx = ens_probs.max(0)
    return classes[pred_idx.item()], round(conf_val.item() * 100.0, 2), "TomatoQualityEnsembleTTA(ResNet50+EfficientNetB0+MobileNetV3)", "3.0.0"


def _run_model(
    image_bytes: bytes,
    crop_type: str,
    model_name: Optional[str] = None,
    batch_id: Optional[str] = None,
    explain: bool = False,
) -> dict:
    """
    Validates crop support, runs inference with the selected crop-specific model,
    computes visual freshness/defect indicators, maps quality category -> grade,
    predicts trained market price, optionally generates Grad-CAM, and persists history.
    """
    t0 = time.perf_counter()
    identify_and_validate_crop(crop_type)
    crop_cfg = get_crop_config(crop_type)

    try:
        image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid or corrupted image: {e}")

    selected_key = model_name or crop_cfg.get("default_model")
    gradcam_info = None
    if selected_key == "ensemble_tta":
        predicted_raw, confidence_score, used_model_name, used_model_version = _run_ensemble_tta(image, crop_cfg)
        if explain:
            eff_meta = _resolve_model_for_crop(crop_cfg, "efficientnet_b0")
            eff_entry = _load_model_entry(eff_meta)
            gradcam_info = generate_gradcam(eff_entry["model"], image_bytes, eff_entry["norm"], eff_entry["input_size"], eff_entry["device"])
    else:
        model_meta = _resolve_model_for_crop(crop_cfg, model_name)
        loaded = _load_model_entry(model_meta)

        transform = transforms.Compose([
            transforms.Resize((loaded["input_size"], loaded["input_size"])),
            transforms.ToTensor(),
            transforms.Normalize(mean=loaded["norm"]["mean"], std=loaded["norm"]["std"]),
        ])
        tensor = transform(image).unsqueeze(0).to(loaded["device"])

        with torch.no_grad():
            output = loaded["model"](tensor)
            probs = torch.softmax(output, dim=1)
            conf_val, pred_idx = probs.max(1)

        predicted_raw = loaded["classes"][pred_idx.item()]
        confidence_score = round(conf_val.item() * 100.0, 2)
        used_model_name = loaded["model_name"]
        used_model_version = loaded["model_version"]
        if explain:
            gradcam_info = generate_gradcam(loaded["model"], image_bytes, loaded["norm"], loaded["input_size"], loaded["device"])

    if predicted_raw in QUALITY_TO_GRADE:
        quality_category = predicted_raw
    else:
        quality_category = CLASS10_TO_QUALITY.get(str(predicted_raw), "Moderate")

    # Modular visual freshness, defect & disease screening
    visual_indicators = analyze_visual_freshness_indicators(image_bytes)
    defect_info = detect_surface_defects(image_bytes, include_annotated=explain)
    disease_info = assess_visual_disease_risk(quality_category, confidence_score, defect_info, visual_indicators)
    grade_info = compute_quality_grade(quality_category, confidence_score, defect_info)
    grade = grade_info["qualityGrade"]

    # Prefer trained tabular regression price predictor when market data exists; fallback to base grade factor
    try:
        trained_price = predict_crop_price(crop_cfg["crop"], quality_grade=grade if grade in GRADE_PRICE_MULTIPLIERS else "C")
    except Exception:
        trained_price = {"status": "unavailable"}

    if trained_price.get("status") == "ok":
        predicted_price = trained_price["predictedPricePerKg"]
        price_unit = "INR/kg"
        price_note = f"Trained {trained_price['modelName']} on AGMARKNET ({trained_price['selectedMarket']})"
    else:
        predicted_price, price_unit, price_note = estimate_demo_price(
            crop_cfg["base_price_inr_per_kg"], grade if grade in GRADE_PRICE_MULTIPLIERS else "C"
        )

    low_conf = confidence_score < LOW_CONFIDENCE_THRESHOLD
    warning_msg = (
        f"Low prediction confidence ({confidence_score}% < {LOW_CONFIDENCE_THRESHOLD}%). "
        "Please verify with a clearer crop image or manual inspection."
        if low_conf
        else None
    )

    analysis_id = f"ML-{uuid.uuid4().hex[:10].upper()}"
    timestamp = datetime.now(timezone.utc).isoformat()
    inference_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    result = {
        "analysisId": analysis_id,
        "batchId": batch_id,
        "cropType": crop_cfg["crop"],
        "predictedCrop": crop_cfg["crop"],
        "qualityCategory": quality_category,
        "qualityGrade": grade,
        "grade": grade,
        "confidence": confidence_score,
        "predictedPrice": predicted_price,
        "priceUnit": price_unit,
        "priceNote": price_note,
        "predictedClass": predicted_raw,
        "freshnessClass": quality_category,
        "modelName": used_model_name,
        "modelVersion": used_model_version,
        "predictionTimestamp": timestamp,
        "inferenceTimeMs": inference_ms,
        "lowConfidenceWarning": low_conf,
        "warning": warning_msg,
        "visualIndicators": visual_indicators,
        "defectAnalysis": defect_info,
        "diseaseScreening": disease_info,
        "trainedPriceEstimate": trained_price if trained_price.get("status") == "ok" else None,
        "gradCam": gradcam_info,
    }
    _save_prediction_record(result)
    return result


@router.get("/crops")
def get_supported_crops():
    """Return all 20 vegetables in the registry with training status & available models."""
    return {"crops": list_registry_summary()}


@router.get("/predictions")
def get_prediction_history(
    batchId: Optional[str] = Query(None),
    cropName: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=100),
):
    """Return persisted ML prediction history."""
    conn = get_connection()
    try:
        sql = "SELECT * FROM ml_predictions WHERE 1=1"
        params = []
        if batchId:
            sql += " AND batchId = ?"
            params.append(batchId)
        if cropName:
            sql += " AND cropName = ?"
            params.append(cropName)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(sql, params).fetchall()
        return {"predictions": [dict(r) for r in rows]}
    finally:
        conn.close()


@router.post("/analyze")
async def analyze(
    image: UploadFile = File(...),
    cropType: str = Form(...),
    modelName: Optional[str] = Form(None),
    batchId: Optional[str] = Form(None),
    explain: bool = Form(False),
):
    if not image.filename:
        raise HTTPException(status_code=400, detail="No image file provided.")

    if image.content_type not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{image.content_type}'. Allowed: JPEG, PNG, WEBP.",
        )

    if not cropType or not cropType.strip():
        raise HTTPException(status_code=400, detail="cropType is required.")

    contents = await image.read()
    if len(contents) > MAX_SIZE:
        raise HTTPException(status_code=400, detail="Image too large. Max 10 MB.")
    if len(contents) == 0:
        raise HTTPException(status_code=400, detail="Uploaded image file is empty.")

    try:
        return _run_model(contents, cropType.strip(), model_name=modelName, batch_id=batchId, explain=explain)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Model inference failed: {e}")


@router.get("/performance")
def get_ml_performance_dashboard():
    """Return real saved evaluation reports, confusion matrices, training curves, and audit metrics."""
    return get_model_performance_summary()


@router.post("/price-predict")
def predict_tabular_price(
    cropType: str = Form("Tomato"),
    qualityGrade: str = Form("A"),
    marketId: Optional[str] = Form(None),
    state: str = Form("Karnataka"),
):
    """Predict price/kg using trained AGMARKNET tabular regression with SHAP explanations."""
    return predict_crop_price(crop_name=cropType, quality_grade=qualityGrade, market_id=marketId, state=state)


@router.get("/forecast-extended/{vegetable}")
def get_extended_forecast(
    vegetable: str,
    horizonDays: int = Query(7, ge=7, le=30),
    marketId: Optional[str] = Query(None),
    state: str = Query("Karnataka"),
):
    """7-day or 30-day chronological time-series price forecast."""
    return forecast_prices(crop_name=vegetable, horizon_days=horizonDays, market_id=marketId, state=state)


@router.get("/demand/{vegetable}")
def get_crop_demand(vegetable: str, state: str = Query("Karnataka")):
    """Historical orders + market arrival seasonal demand trend analysis."""
    return forecast_crop_demand(crop_name=vegetable, state=state)


@router.get("/recommend-crops")
def get_crop_recommendations(state: str = Query("Karnataka"), month: Optional[int] = Query(None), limit: int = Query(5, ge=1, le=20)):
    """Recommend profitable crops based on historical AGMARKNET price stability."""
    return recommend_crops_for_farmer(state=state, month=month, limit=limit)


@router.get("/anomalies")
def get_system_anomalies(contamination: float = Query(0.02, ge=0.005, le=0.2)):
    """Run Isolation Forest anomaly detection across market prices, orders, and ML predictions."""
    return run_anomaly_scan(contamination=contamination)


@router.get("/monitoring")
def get_mlops_monitoring(crop: str = Query("Tomato"), state: str = Query("Karnataka")):
    """Return logged ML prediction metrics and market price drift status."""
    return {
        "predictionStats": get_prediction_monitoring_stats(),
        "priceDrift": detect_market_price_drift(crop_name=crop, state=state),
    }


@router.get("/registry/db")
def get_sql_model_registry():
    """Return full SQLite ml_model_registry synced with real saved evaluation metrics."""
    return {"models": sync_model_registry_db()}


@router.post("/registry/select")
def select_active_model(
    cropType: str = Form("Tomato"),
    modelKey: str = Form(...),
    _admin: dict = Depends(require_role("admin")),
):
    """Admin-only model selection / rollback with checkpoint validation."""
    res = validate_and_select_model(crop_type=cropType, model_key=modelKey)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error", "Model switch failed"))
    return res
