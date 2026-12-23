"""
Step 3 & Step 4: Multi-Vegetable Model Registry & Quality Grading Configuration.
- Maintains explicit per-crop configuration for all 20 supported/planned vegetables.
- Only crops with validated datasets & trained models are marked active (currently Tomato).
- Crops without datasets are marked 'pending_model_training' and NEVER fall back to the tomato model.
"""
import os
from typing import Dict, Any, Optional

MODELS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")
LOCAL_EXT_MODELS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models_ext")
EXT_MODELS_DIR = os.environ.get(
    "AGRITRUST_MODELS_DIR",
    LOCAL_EXT_MODELS_DIR if os.path.exists(os.path.join(LOCAL_EXT_MODELS_DIR, "registry_active.json")) else "D:/agritrust_ml_store/models",
)
LOW_CONFIDENCE_THRESHOLD = 60.0  # percent

QUALITY_TO_GRADE = {
    "Fresh": "A",
    "Moderate": "B",
    "Spoiled": "C",
}

GRADE_PRICE_MULTIPLIERS = {
    "A": 1.15,
    "B": 0.85,
    "C": 0.50,
}

# 20-Vegetable Scalable Registry
VEGETABLE_REGISTRY: Dict[str, Dict[str, Any]] = {
    "Tomato": {
        "crop": "Tomato",
        "status": "active",
        "supported": True,
        "dataset": "fgrade (5,122 train / 1,275 test)",
        "base_price_inr_per_kg": 30.0,
        "classes": ["Fresh", "Moderate", "Spoiled"],
        "default_model": "ensemble_tta",
        "models": {
            "ensemble_tta": {
                "model_name": "TomatoQualityEnsembleTTA(ResNet50+EfficientNetB0+MobileNetV3)",
                "model_version": "3.0.0",
                "checkpoint": os.path.join(MODELS_DIR, "tomato_resnet50_3class.pth"),
                "architecture": "ensemble_tta",
                "num_classes": 3,
                "input_size": 224,
            },
            "efficientnet_b0": {
                "model_name": "TomatoQualityClassifier(efficientnet_b0)",
                "model_version": "2.0.0",
                "checkpoint": os.path.join(MODELS_DIR, "tomato_efficientnet_b0_3class.pth"),
                "architecture": "efficientnet_b0",
                "num_classes": 3,
                "input_size": 224,
            },
            "mobilenet_v3_small": {
                "model_name": "TomatoQualityClassifier(mobilenet_v3_small)",
                "model_version": "2.0.0",
                "checkpoint": os.path.join(MODELS_DIR, "tomato_mobilenet_v3_small_3class.pth"),
                "architecture": "mobilenet_v3_small",
                "num_classes": 3,
                "input_size": 224,
            },
            "resnet50": {
                "model_name": "TomatoQualityClassifier(resnet50)",
                "model_version": "2.0.0",
                "checkpoint": os.path.join(MODELS_DIR, "tomato_resnet50_3class.pth"),
                "architecture": "resnet50",
                "num_classes": 3,
                "input_size": 224,
            },
            "transfer_10class": {
                "model_name": "TomatoTransferClassifier(MobileNetV3-Small-10Class)",
                "model_version": "1.5.0",
                "checkpoint": os.path.join(MODELS_DIR, "tomato_transfer_classifier.pth"),
                "architecture": "transfer_10class",
                "num_classes": 10,
                "input_size": 224,
            },
            "baseline_cnn": {
                "model_name": "TomatoClassifierCNN(Baseline)",
                "model_version": "1.0.0",
                "checkpoint": os.path.join(MODELS_DIR, "tomato_classifier.pth"),
                "architecture": "baseline_cnn",
                "num_classes": 10,
                "input_size": 128,
            },
        },
    },
    "Potato": {
        "crop": "Potato",
        "status": "active",
        "supported": True,
        "dataset": "HuggingFace jojogo9/freshness_of_fruits_and_veges_256 (640 imgs: 448 train / 95 val / 97 test)",
        "base_price_inr_per_kg": 18.0,
        "classes": ["Fresh", "Spoiled"],
        "default_model": "efficientnet_b0",
        "models": {
            "efficientnet_b0": {
                "model_name": "PotatoQualityClassifier(efficientnet_b0)",
                "model_version": "1.0.0",
                "checkpoint": os.path.join(MODELS_DIR, "potato_efficientnet_b0_2class.pth"),
                "architecture": "efficientnet_b0",
                "num_classes": 2,
                "input_size": 224,
            },
            "mobilenet_v3_small": {
                "model_name": "PotatoQualityClassifier(mobilenet_v3_small)",
                "model_version": "1.0.0",
                "checkpoint": os.path.join(MODELS_DIR, "potato_mobilenet_v3_small_2class.pth"),
                "architecture": "mobilenet_v3_small",
                "num_classes": 2,
                "input_size": 224,
            },
            "baseline_cnn": {
                "model_name": "PotatoClassifierCNN(Baseline)",
                "model_version": "1.0.0",
                "checkpoint": os.path.join(MODELS_DIR, "potato_baseline_cnn_2class.pth"),
                "architecture": "baseline_cnn",
                "num_classes": 2,
                "input_size": 128,
            },
        },
    },
    # 19 Planned Vegetables — Pending Dataset & Model Training
    "Onion": {"crop": "Onion", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 25.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Carrot": {"crop": "Carrot", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 35.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Cabbage": {"crop": "Cabbage", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 20.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Cauliflower": {"crop": "Cauliflower", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 28.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Brinjal": {"crop": "Brinjal", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 30.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Capsicum": {"crop": "Capsicum", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 55.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Green Chilli": {"crop": "Green Chilli", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 60.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Cucumber": {"crop": "Cucumber", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 24.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Beans": {"crop": "Beans", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 50.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Okra": {"crop": "Okra", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 40.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Spinach": {"crop": "Spinach", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 25.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Radish": {"crop": "Radish", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 22.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Beetroot": {"crop": "Beetroot", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 32.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Pumpkin": {"crop": "Pumpkin", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 18.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Bottle Gourd": {"crop": "Bottle Gourd", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 22.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Bitter Gourd": {"crop": "Bitter Gourd", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 42.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Ridge Gourd": {"crop": "Ridge Gourd", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 38.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Green Peas": {"crop": "Green Peas", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 65.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Sweet Corn": {"crop": "Sweet Corn", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 30.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Broccoli": {"crop": "Broccoli", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 70.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Garlic": {"crop": "Garlic", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 110.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Ginger": {"crop": "Ginger", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 90.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Sweet Potato": {"crop": "Sweet Potato", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 28.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Snake Gourd": {"crop": "Snake Gourd", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 32.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Drumstick": {"crop": "Drumstick", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 55.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Lettuce": {"crop": "Lettuce", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 60.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Spring Onion": {"crop": "Spring Onion", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 40.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
    "Raw Banana": {"crop": "Raw Banana", "status": "pending_model_training", "supported": False, "dataset": None, "base_price_inr_per_kg": 26.0, "classes": ["Fresh", "Moderate", "Spoiled"], "models": {}},
}


def normalize_crop_name(crop_type: str) -> Optional[str]:
    cleaned = " ".join((crop_type or "").strip().split()).lower()
    if cleaned in ("chilli", "chili", "green chili"):
        return "Green Chilli"
    for name in VEGETABLE_REGISTRY:
        if name.lower() == cleaned:
            return name
    return None


def reload_external_models():
    """Load validated crop models trained in EXT_MODELS_DIR/registry_active.json."""
    import json
    active_json = os.path.join(EXT_MODELS_DIR, "registry_active.json")
    if not os.path.exists(active_json):
        return
    try:
        with open(active_json, "r", encoding="utf-8") as f:
            entries = json.load(f)
        for crop_name, info in entries.items():
            if crop_name not in VEGETABLE_REGISTRY:
                continue
            models = info.get("models", {})
            valid_models = {}
            for k, v in models.items():
                ckpt = v.get("checkpoint", "")
                if ckpt and not os.path.exists(ckpt):
                    alt = os.path.join(EXT_MODELS_DIR, os.path.basename(ckpt))
                    if os.path.exists(alt):
                        v = {**v, "checkpoint": alt}
                        ckpt = alt
                if ckpt and os.path.exists(ckpt):
                    valid_models[k] = v
            if not valid_models:
                continue
            default_m = info.get("default_model")
            if default_m not in valid_models:
                default_m = next(iter(valid_models.keys()))
            VEGETABLE_REGISTRY[crop_name].update({
                "status": "active",
                "supported": True,
                "dataset": info.get("dataset") or VEGETABLE_REGISTRY[crop_name].get("dataset"),
                "classes": info.get("classes") or ["Fresh", "Spoiled"],
                "default_model": default_m,
                "models": valid_models,
            })
    except Exception:
        pass


reload_external_models()


def get_crop_config(crop_type: str) -> Optional[Dict[str, Any]]:
    reload_external_models()
    canonical = normalize_crop_name(crop_type)
    if not canonical:
        return None
    return VEGETABLE_REGISTRY[canonical]


def list_registry_summary() -> list[dict]:
    reload_external_models()
    items = []
    for name, cfg in VEGETABLE_REGISTRY.items():
        available_models = [
            {
                "key": k,
                "modelName": m["model_name"],
                "modelVersion": m["model_version"],
                "available": os.path.exists(m["checkpoint"]),
            }
            for k, m in cfg.get("models", {}).items()
            if os.path.exists(m["checkpoint"])
        ]
        items.append({
            "crop": name,
            "status": cfg["status"],
            "supported": cfg["supported"] and len(available_models) > 0,
            "dataset": cfg["dataset"],
            "defaultModel": cfg.get("default_model"),
            "availableModels": available_models,
        })
    return items
