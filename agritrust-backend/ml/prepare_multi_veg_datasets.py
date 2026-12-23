"""
Stream, validate, deduplicate, and split verified HuggingFace agricultural datasets
via the HuggingFace Datasets Server /rows API (zero parquet downloads, <30 MB RAM)
into D:/agritrust_ml_store/datasets/processed/<slug>/{train,validation,test}/{fresh,spoiled}.
"""
import concurrent.futures
import hashlib
import io
import json
import os
import random
import shutil
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from PIL import Image

STORE_ROOT = "D:/agritrust_ml_store"
PROC_ROOT = os.path.join(STORE_ROOT, "datasets", "processed")
CACHE_DIR = os.path.join(STORE_ROOT, "hf_parquet")
MANIFEST_PATH = os.path.join(STORE_ROOT, "dataset_manifest.json")

MAX_PER_CLASS = 180
SEED = 42

DATASET_SPECS = [
    {
        "dataset_id": "Densu341/Fresh-rotten-fruit",
        "label_col": "label",
        "mapping": {
            "freshbittergroud": ("Bitter Gourd", "fresh"),
            "rottenbittergroud": ("Bitter Gourd", "spoiled"),
            "freshcapsicum": ("Capsicum", "fresh"),
            "rottencapsicum": ("Capsicum", "spoiled"),
            "freshcucumber": ("Cucumber", "fresh"),
            "rottencucumber": ("Cucumber", "spoiled"),
            "freshokra": ("Okra", "fresh"),
            "rottenokra": ("Okra", "spoiled"),
            "freshbanana": ("Raw Banana", "fresh"),
            "rottenbanana": ("Raw Banana", "spoiled"),
        },
    },
    {
        "dataset_id": "InriaXagriscienceFM/multifaceted_snake_gourd_leaf_disease_da_classification",
        "label_col": "label",
        "mapping": {
            "Healthy": ("Snake Gourd", "fresh"),
            "Anthracnose": ("Snake Gourd", "spoiled"),
            "Yellow": ("Snake Gourd", "spoiled"),
        },
    },
    {
        "dataset_id": "Project-AgML/corn_maize_leaf_disease",
        "label_col": "label",
        "mapping": {
            "Healthy": ("Sweet Corn", "fresh"),
            "Blight": ("Sweet Corn", "spoiled"),
            "Common_Rust": ("Sweet Corn", "spoiled"),
            "Gray_Leaf_Spot": ("Sweet Corn", "spoiled"),
        },
    },
    {
        "dataset_id": "AI-Lab-Makerere/beans",
        "label_col": "labels",
        "mapping": {
            "healthy": ("Beans", "fresh"),
            "angular_leaf_spot": ("Beans", "spoiled"),
            "bean_rust": ("Beans", "spoiled"),
        },
    },
    {
        "dataset_id": "Project-AgML/pea_seed_viability_classification",
        "label_col": "label",
        "mapping": {
            "live": ("Green Peas", "fresh"),
            "dead": ("Green Peas", "spoiled"),
        },
    },
    {
        "dataset_id": "InriaXagriscienceFM/pumpkin_squash_pumkindiseases_classification",
        "label_col": "label",
        "mapping": {
            "Healthy Leaf": ("Pumpkin", "fresh"),
            "Bacterial Leaf Spot": ("Pumpkin", "spoiled"),
            "Downy Mildew": ("Pumpkin", "spoiled"),
            "Mosaic Disease": ("Pumpkin", "spoiled"),
            "Powdery_Mildew": ("Pumpkin", "spoiled"),
        },
    },
    {
        "dataset_id": "Project-AgML/IDDMSLD_spinach_leaf_disease_classification",
        "label_col": "label",
        "mapping": {
            "Healthy-Leaf": ("Spinach", "fresh"),
            "Anthracnose": ("Spinach", "spoiled"),
            "Bacterial-Spot": ("Spinach", "spoiled"),
            "Downy-Mildew": ("Spinach", "spoiled"),
            "Pest-Damage": ("Spinach", "spoiled"),
        },
    },
    {
        "dataset_id": "Project-AgML/radish_leaf_disease_classification",
        "label_col": "label",
        "mapping": {
            "Fresh leaf": ("Radish", "fresh"),
            "Black leaf spot": ("Radish", "spoiled"),
            "Downey mildew": ("Radish", "spoiled"),
            "Mosaic virus": ("Radish", "spoiled"),
            "flea beetle": ("Radish", "spoiled"),
        },
    },
    {
        "dataset_id": "InriaXagriscienceFM/sweet_potato_photos_of_healthy_and_virus_infected_swe_classi",
        "label_col": "label",
        "mapping": {
            "Africa_No_Symptoms_SPL": ("Sweet Potato", "fresh"),
            "SP Virus": ("Sweet Potato", "spoiled"),
        },
    },
    {
        "dataset_id": "InriaXagriscienceFM/bottle_gourd_cair_bgd_2025_annotated_for_bott_classification",
        "label_col": "label",
        "mapping": {
            "Healthy Leaf": ("Bottle Gourd", "fresh"),
            "Mature Gourd": ("Bottle Gourd", "fresh"),
            "Anthracnose": ("Bottle Gourd", "spoiled"),
            "Downy Mildew": ("Bottle Gourd", "spoiled"),
            "Dry Leaf": ("Bottle Gourd", "spoiled"),
            "Pest Infestation": ("Bottle Gourd", "spoiled"),
        },
    },
    {
        "dataset_id": "WaruniSHA/chilli-diseases",
        "label_col": "label",
        "mapping": {
            "good": ("Green Chilli", "fresh"),
            "Anthracnose": ("Green Chilli", "spoiled"),
            "Cercospora leaf spot Cercospora capsicib  (frog -eye)": ("Green Chilli", "spoiled"),
            "Chilli Leaf Curl Disease": ("Green Chilli", "spoiled"),
            "Powdery mildew - Leveillula taurica": ("Green Chilli", "spoiled"),
            "warms": ("Green Chilli", "spoiled"),
        },
    },
    {
        "dataset_id": "InriaXagriscienceFM/lettuce_diseases_kaggle_classification",
        "label_col": "label",
        "mapping": {
            "Healthy": ("Lettuce", "fresh"),
            "Bacterial": ("Lettuce", "spoiled"),
            "Downy_mildew_on_lettuce": ("Lettuce", "spoiled"),
            "Powdery_mildew_on_lettuce": ("Lettuce", "spoiled"),
            "Septoria_blight_on_lettuce": ("Lettuce", "spoiled"),
            "Viral": ("Lettuce", "spoiled"),
            "Wilt_and_leaf_blight_on_lettuce": ("Lettuce", "spoiled"),
        },
    },
    {
        "dataset_id": "Project-AgML/BrinjalFruitX_disease_classification",
        "label_col": "label",
        "mapping": {
            "Healty Brinjal": ("Brinjal", "fresh"),
            "Brinjal Fruit Creaking": ("Brinjal", "spoiled"),
            "Phomopsis Bright": ("Brinjal", "spoiled"),
            "Shoot and Fruit Borer": ("Brinjal", "spoiled"),
            "Wet Rot": ("Brinjal", "spoiled"),
        },
    },
    {
        "dataset_id": "Project-AgML/VegNet_cauliflower_disease_classification",
        "label_col": "label",
        "mapping": {
            "No disease": ("Cauliflower", "fresh"),
            "Bacterial spot rot": ("Cauliflower", "spoiled"),
            "Black Rot": ("Cauliflower", "spoiled"),
            "Downy Mildew": ("Cauliflower", "spoiled"),
        },
    },
    {
        "dataset_id": "InriaXagriscienceFM/ridge_gourd_plant_disease_for_classification",
        "label_col": "label",
        "mapping": {
            "Ridge Gourd Healthy": ("Ridge Gourd", "fresh"),
            "Ridge Gourd Anthracnose": ("Ridge Gourd", "spoiled"),
            "Ridge Gourd CMV": ("Ridge Gourd", "spoiled"),
        },
    },
]


def _get_json(url: str) -> dict:
    import time, urllib.error
    for attempt in range(5):
        req = urllib.request.Request(url, headers={"User-Agent": "AgriTrust-ML/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                time.sleep(0.35)
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 4:
                wait = 3 * (attempt + 1)
                print(f"  [RATE_LIMIT 429] sleeping {wait}s...")
                time.sleep(wait)
                continue
            raise


def _fetch_image_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "AgriTrust-ML/1.0"})
    with urllib.request.urlopen(req, timeout=25) as resp:
        return resp.read()


def _crop_done(collected: dict, target_crops: set[str]) -> bool:
    for c in target_crops:
        if len(collected[c]["fresh"]) < MAX_PER_CLASS or len(collected[c]["spoiled"]) < MAX_PER_CLASS:
            return False
    return True


def prepare_all():
    os.makedirs(PROC_ROOT, exist_ok=True)
    if os.path.exists(CACHE_DIR):
        shutil.rmtree(CACHE_DIR, ignore_errors=True)

    rng = random.Random(SEED)
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "store_root": STORE_ROOT,
        "crops": {},
    }
    if os.path.exists(MANIFEST_PATH):
        try:
            with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
                manifest["crops"] = json.load(f).get("crops", {})
        except Exception:
            pass

    for spec in DATASET_SPECS:
        ds_id = spec["dataset_id"]
        label_col = spec["label_col"]
        mapping = spec["mapping"]
        target_crops = sorted({crop for crop, _ in mapping.values()})

        missing_crops = [
            c for c in target_crops
            if not os.path.isdir(os.path.join(PROC_ROOT, c.lower().replace(" ", "_"), "test"))
        ]
        if not missing_crops:
            print(f"[SKIP] {ds_id} -> {target_crops} already prepared.")
            continue

        print(f"\n=== Streaming {ds_id} for {missing_crops} ===")
        info = _get_json(f"https://datasets-server.huggingface.co/info?dataset={urllib.parse.quote(ds_id)}")
        cfg_key, ds_info = list(info["dataset_info"].items())[0]
        splits_api = _get_json(f"https://datasets-server.huggingface.co/splits?dataset={urllib.parse.quote(ds_id)}")
        split_entries = splits_api.get("splits", [])
        label_names = ds_info["features"][label_col]["names"]
        splits_meta = {s["split"]: {"config": s["config"], "num_examples": ds_info.get("splits", {}).get(s["split"], {}).get("num_examples", 2000)} for s in split_entries}

        idx_to_target = {}
        for idx, name in enumerate(label_names):
            if name in mapping and mapping[name][0] in missing_crops:
                idx_to_target[idx] = mapping[name]

        collected = {c: {"fresh": [], "spoiled": []} for c in missing_crops}
        seen_hashes = set()
        dupes = 0
        corrupted = 0
        target_set = set(missing_crops)

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            for split_name, smeta in splits_meta.items():
                if _crop_done(collected, target_set):
                    break
                cfg_name = smeta.get("config", cfg_key)
                total_rows = int(smeta.get("num_examples", 2000))
                page_len = 100
                offsets = list(range(0, total_rows, page_len))
                rng.shuffle(offsets)

                for off in offsets:
                    if _crop_done(collected, target_set):
                        break
                    try:
                        page = _get_json(
                            f"https://datasets-server.huggingface.co/rows?dataset={urllib.parse.quote(ds_id)}"
                            f"&config={urllib.parse.quote(cfg_name)}"
                            f"&split={urllib.parse.quote(split_name)}&offset={off}&length={page_len}"
                        )
                    except Exception as exc:
                        print(f"  [WARN] rows fetch failed ({split_name}@{off}): {exc}")
                        continue

                    to_fetch = []
                    for r in page.get("rows", []):
                        row = r.get("row", {})
                        lbl_idx = row.get(label_col)
                        if lbl_idx not in idx_to_target:
                            continue
                        crop_name, cls_name = idx_to_target[lbl_idx]
                        if len(collected[crop_name][cls_name]) >= MAX_PER_CLASS:
                            continue
                        src = (row.get("image") or {}).get("src")
                        if src:
                            to_fetch.append((crop_name, cls_name, src))

                    if not to_fetch:
                        continue

                    futs = {pool.submit(_fetch_image_bytes, src): (c, cls) for c, cls, src in to_fetch}
                    for fut in concurrent.futures.as_completed(futs):
                        crop_name, cls_name = futs[fut]
                        if len(collected[crop_name][cls_name]) >= MAX_PER_CLASS:
                            continue
                        try:
                            raw_bytes = fut.result()
                            h = hashlib.sha256(raw_bytes).hexdigest()
                            if h in seen_hashes:
                                dupes += 1
                                continue
                            im = Image.open(io.BytesIO(raw_bytes))
                            im.verify()
                            im = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
                            if im.width < 32 or im.height < 32:
                                corrupted += 1
                                continue
                            im.thumbnail((512, 512))
                            seen_hashes.add(h)
                            collected[crop_name][cls_name].append((h[:12], im))
                        except Exception:
                            corrupted += 1

        for crop_name in missing_crops:
            total_imgs = sum(len(collected[crop_name][c]) for c in ("fresh", "spoiled"))
            if total_imgs == 0:
                print(f"  [WARN] {crop_name}: 0 images collected, skipping directory creation.")
                continue
            slug = crop_name.lower().replace(" ", "_")
            crop_dir = os.path.join(PROC_ROOT, slug)
            counts = {"train": {}, "validation": {}, "test": {}}
            for cls_name in ("fresh", "spoiled"):
                items = collected[crop_name][cls_name]
                rng.shuffle(items)
                n = len(items)
                n_train = int(n * 0.70)
                n_val = int(n * 0.15)
                splits = {
                    "train": items[:n_train],
                    "validation": items[n_train : n_train + n_val],
                    "test": items[n_train + n_val :],
                }
                for split_name, split_items in splits.items():
                    out_dir = os.path.join(crop_dir, split_name, cls_name)
                    os.makedirs(out_dir, exist_ok=True)
                    for idx_i, (hid, im) in enumerate(split_items):
                        im.save(os.path.join(out_dir, f"{slug}_{cls_name}_{idx_i}_{hid}.jpg"), format="JPEG", quality=92)
                    counts[split_name][cls_name] = len(split_items)

            manifest["crops"][crop_name] = {
                "source_dataset": f"https://huggingface.co/datasets/{ds_id}",
                "total_images": sum(len(collected[crop_name][c]) for c in ("fresh", "spoiled")),
                "duplicates_removed": dupes,
                "corrupted_rejected": corrupted,
                "splits": counts,
            }
            print(f"  [SAVED] {crop_name}: total={manifest['crops'][crop_name]['total_images']} splits={counts}")

        with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)

    print(f"\nManifest saved to {MANIFEST_PATH}")


if __name__ == "__main__":
    prepare_all()
