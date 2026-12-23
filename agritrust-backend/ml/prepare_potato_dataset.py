"""
Phase 3: Verified Potato Dataset Collection, Deduplication, Quality Audit & 70/15/15 Split.
Downloads `jojogo9/freshness_of_fruits_and_veges_256` from HuggingFace, extracts ONLY
FreshPotato (label=9) and RottenPotato (label=21), removes temporary parquet to save disk,
deduplicates via SHA-256, checks image quality, and writes leakage-free splits to
datasets/processed/potato/{train,validation,test}/{fresh,spoiled}/.
"""
import hashlib
import io
import json
import os
import random
import urllib.request
from datetime import datetime, timezone

import pyarrow.parquet as pq
from PIL import Image

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARQUET_URL = "https://huggingface.co/datasets/jojogo9/freshness_of_fruits_and_veges_256/resolve/main/train_256.parquet"
TMP_PARQUET = os.path.join(BACKEND_DIR, "datasets", "raw", "potato", "_tmp_train_256.parquet")
RAW_POTATO_DIR = os.path.join(BACKEND_DIR, "datasets", "raw", "potato")
PROC_POTATO_DIR = os.path.join(BACKEND_DIR, "datasets", "processed", "potato")
REPORT_PATH = os.path.join(BACKEND_DIR, "ml", "reports", "potato_dataset_audit.json")

LABEL_MAP = {
    9: "fresh",    # FreshPotato
    21: "spoiled", # RottenPotato
}


def prepare_potato_dataset(seed: int = 42) -> dict:
    os.makedirs(RAW_POTATO_DIR, exist_ok=True)
    os.makedirs(PROC_POTATO_DIR, exist_ok=True)

    print(f"Downloading verified dataset from {PARQUET_URL} ...")
    req = urllib.request.Request(PARQUET_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=180) as resp, open(TMP_PARQUET, "wb") as out:
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)

    print("Extracting FreshPotato (9) and RottenPotato (21)...")
    table = pq.read_table(TMP_PARQUET)
    df = table.to_pandas()
    sub = df[df["label"].isin(LABEL_MAP.keys())].reset_index(drop=True)

    seen_hashes = set()
    corrupted = 0
    duplicates = 0
    low_res = 0
    per_class_records = {"fresh": [], "spoiled": []}

    for idx, row in sub.iterrows():
        cls_name = LABEL_MAP[int(row["label"])]
        img_obj = row["image"]
        raw_bytes = img_obj["bytes"] if isinstance(img_obj, dict) else img_obj
        if not raw_bytes:
            corrupted += 1
            continue
        sha = hashlib.sha256(raw_bytes).hexdigest()
        if sha in seen_hashes:
            duplicates += 1
            continue
        try:
            pil = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
            w, h = pil.size
            if w < 64 or h < 64:
                low_res += 1
                continue
        except Exception:
            corrupted += 1
            continue

        seen_hashes.add(sha)
        raw_cls_dir = os.path.join(RAW_POTATO_DIR, cls_name)
        os.makedirs(raw_cls_dir, exist_ok=True)
        fname = f"potato_{cls_name}_{idx:04d}.jpg"
        raw_path = os.path.join(raw_cls_dir, fname)
        pil.save(raw_path, format="JPEG", quality=95)
        per_class_records[cls_name].append((fname, pil))

    # Delete temp parquet immediately to keep disk usage minimal
    if os.path.exists(TMP_PARQUET):
        os.remove(TMP_PARQUET)

    # Leakage-free 70/15/15 split
    rng = random.Random(seed)
    split_counts = {s: {"fresh": 0, "spoiled": 0} for s in ("train", "validation", "test")}
    for cls_name, items in per_class_records.items():
        rng.shuffle(items)
        n = len(items)
        n_train = int(n * 0.70)
        n_val = int(n * 0.15)
        splits = {
            "train": items[:n_train],
            "validation": items[n_train : n_train + n_val],
            "test": items[n_train + n_val :],
        }
        for sp_name, sp_items in splits.items():
            out_dir = os.path.join(PROC_POTATO_DIR, sp_name, cls_name)
            os.makedirs(out_dir, exist_ok=True)
            for fname, pil in sp_items:
                pil.save(os.path.join(out_dir, fname), format="JPEG", quality=95)
                split_counts[sp_name][cls_name] += 1

    audit = {
        "crop": "Potato",
        "source": "HuggingFace: jojogo9/freshness_of_fruits_and_veges_256 (FreshPotato & RottenPotato)",
        "sourceUrl": "https://huggingface.co/datasets/jojogo9/freshness_of_fruits_and_veges_256",
        "datasetVersion": "1.0.0",
        "classes": ["fresh", "spoiled"],
        "totalExtracted": int(len(sub)),
        "uniqueValidImages": sum(len(v) for v in per_class_records.values()),
        "duplicatesRemoved": duplicates,
        "corruptedRemoved": corrupted,
        "lowResRemoved": low_res,
        "classDistribution": {k: len(v) for k, v in per_class_records.items()},
        "splitCounts": split_counts,
        "preparedAt": datetime.now(timezone.utc).isoformat(),
    }
    os.makedirs(os.path.dirname(REPORT_PATH), exist_ok=True)
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(audit, f, indent=2)
    print(json.dumps(audit, indent=2))
    return audit


if __name__ == "__main__":
    prepare_potato_dataset()
