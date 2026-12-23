"""
Train, evaluate, compare (baseline_cnn vs mobilenet_v3_small vs efficientnet_b0),
and register every prepared vegetable dataset in D:/agritrust_ml_store/datasets/processed/.
"""
import json
import os
import sys
from datetime import datetime, timezone

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from ml.registry import normalize_crop_name
from ml.train_crop_pipeline import run_crop_suite

PROC_ROOT = "D:/agritrust_ml_store/datasets/processed"
MODELS_DIR = "D:/agritrust_ml_store/models"
MANIFEST_PATH = "D:/agritrust_ml_store/dataset_manifest.json"
ACTIVE_JSON = os.path.join(MODELS_DIR, "registry_active.json")


def main(epochs: int = 5):
    os.makedirs(MODELS_DIR, exist_ok=True)
    manifest = {}
    if os.path.exists(MANIFEST_PATH):
        with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
            manifest = json.load(f).get("crops", {})

    active_entries = {}
    if os.path.exists(ACTIVE_JSON):
        with open(ACTIVE_JSON, "r", encoding="utf-8") as f:
            active_entries = json.load(f)

    if not os.path.isdir(PROC_ROOT):
        print(f"No prepared datasets directory found at {PROC_ROOT}")
        return

    for slug in sorted(os.listdir(PROC_ROOT)):
        crop_dir = os.path.join(PROC_ROOT, slug)
        if not os.path.isdir(os.path.join(crop_dir, "test")):
            continue
        crop_name = normalize_crop_name(slug.replace("_", " "))
        if not crop_name:
            print(f"[SKIP] Unknown crop slug: {slug}")
            continue
        if crop_name in active_entries and os.path.exists(active_entries[crop_name].get("best_checkpoint", "")):
            print(f"[SKIP] {crop_name} already trained & registered.")
            continue

        print(f"\n================ TRAINING {crop_name} ================")
        summary = run_crop_suite(
            crop_name=crop_name,
            epochs=epochs,
            proc_root=PROC_ROOT,
            models_dir=MODELS_DIR,
            arch_names=["mobilenet_v3_small", "efficientnet_b0"],
        )
        m_info = manifest.get(crop_name, {})
        best_arch = summary["bestModel"]
        best_ckpt = next(m["checkpoint"] for m in summary["models"] if m["architecture"] == best_arch)

        models_map = {}
        for m in summary["models"]:
            arch = m["architecture"]
            models_map[arch] = {
                "model_name": f"{crop_name.replace(' ', '')}QualityClassifier({arch})",
                "model_version": "1.0.0",
                "checkpoint": m["checkpoint"],
                "architecture": arch,
                "num_classes": 2,
                "input_size": 128 if arch == "baseline_cnn" else 224,
                "test_accuracy": m["test_accuracy"],
                "macro_f1": m["macro_f1"],
            }

        active_entries[crop_name] = {
            "crop": crop_name,
            "status": "active",
            "supported": True,
            "dataset": m_info.get("source_dataset", f"Prepared dataset ({slug})"),
            "classes": ["Fresh", "Spoiled"],
            "default_model": best_arch,
            "best_checkpoint": best_ckpt,
            "best_accuracy": summary["bestAccuracy"],
            "best_macro_f1": summary["bestMacroF1"],
            "models": models_map,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        with open(ACTIVE_JSON, "w", encoding="utf-8") as f:
            json.dump(active_entries, f, indent=2)
        print(f"[REGISTERED] {crop_name} -> best={best_arch} acc={summary['bestAccuracy']} f1={summary['bestMacroF1']}")


if __name__ == "__main__":
    main(epochs=4)
