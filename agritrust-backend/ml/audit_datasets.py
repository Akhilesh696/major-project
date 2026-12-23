"""
Step 1: Dataset Audit for AgriTrust ML.
Inspects all datasets under ml/data without modifying any original files:
- Image readability / corruption check
- Image resolution & color mode stats
- Exact duplicate detection (SHA-256) within and across splits
- Filename & hash leakage between Training_set and Testing_set
- Class distribution & imbalance ratio (10-class and 3-grade Fresh/Moderate/Spoiled)
Saves report to ml/reports/dataset_audit_report.json.
"""
import os
import json
import hashlib
from collections import Counter, defaultdict
from PIL import Image

CLASS_TO_GRADE = {
    "0": "Fresh", "1": "Fresh", "2": "Fresh",
    "3": "Moderate", "4": "Moderate", "5": "Moderate", "6": "Moderate",
    "7": "Spoiled", "8": "Spoiled", "9": "Spoiled",
}


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def audit_split(split_dir: str) -> dict:
    class_counts = Counter()
    grade_counts = Counter()
    corrupted = []
    modes = Counter()
    sizes = Counter()
    hashes = defaultdict(list)
    basenames = set()

    if not os.path.isdir(split_dir):
        return {"exists": False}

    classes = sorted(d for d in os.listdir(split_dir) if os.path.isdir(os.path.join(split_dir, d)))
    for cls in classes:
        cls_dir = os.path.join(split_dir, cls)
        for fname in sorted(os.listdir(cls_dir)):
            if not fname.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                continue
            fpath = os.path.join(cls_dir, fname)
            basenames.add(fname)
            try:
                with Image.open(fpath) as im:
                    im.verify()
                with Image.open(fpath) as im:
                    modes[im.mode] += 1
                    sizes[f"{im.width}x{im.height}"] += 1
                fhash = sha256_file(fpath)
                hashes[fhash].append(f"{cls}/{fname}")
                class_counts[cls] += 1
                grade_counts[CLASS_TO_GRADE.get(cls, "Unknown")] += 1
            except Exception as e:
                corrupted.append({"file": f"{cls}/{fname}", "error": str(e)})

    dup_groups = [paths for paths in hashes.values() if len(paths) > 1]
    total = sum(class_counts.values())
    max_c = max(class_counts.values()) if class_counts else 0
    min_c = min(class_counts.values()) if class_counts else 0

    return {
        "exists": True,
        "total_images": total,
        "corrupted_count": len(corrupted),
        "corrupted_files": corrupted[:20],
        "class_counts": dict(sorted(class_counts.items(), key=lambda x: int(x[0]) if x[0].isdigit() else x[0])),
        "grade_counts": dict(grade_counts),
        "imbalance_ratio": round(max_c / min_c, 2) if min_c > 0 else None,
        "image_modes": dict(modes),
        "top_resolutions": dict(sizes.most_common(5)),
        "internal_duplicate_groups": len(dup_groups),
        "internal_duplicate_extra_files": sum(len(g) - 1 for g in dup_groups),
        "_hashes": set(hashes.keys()),
        "_basenames": basenames,
    }


def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    data_root = os.path.join(script_dir, "data", "fgrade", "data")
    reports_dir = os.path.join(script_dir, "reports")
    os.makedirs(reports_dir, exist_ok=True)

    train_res = audit_split(os.path.join(data_root, "Training_set"))
    test_res = audit_split(os.path.join(data_root, "Testing_set"))

    train_hashes = train_res.pop("_hashes", set())
    test_hashes = test_res.pop("_hashes", set())
    train_names = train_res.pop("_basenames", set())
    test_names = test_res.pop("_basenames", set())

    hash_leakage = train_hashes & test_hashes
    name_leakage = train_names & test_names

    report = {
        "dataset": "fgrade (Tomato Storage Days 1-10)",
        "data_root": data_root,
        "training_set": train_res,
        "testing_set": test_res,
        "leakage_check": {
            "filename_overlap_count": len(name_leakage),
            "exact_hash_overlap_count": len(hash_leakage),
            "leakage_detected": len(hash_leakage) > 0 or len(name_leakage) > 0,
        },
        "other_vegetables_datasets": "None present in ml/data; marked pending_model_training.",
    }

    out_path = os.path.join(reports_dir, "dataset_audit_report.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print(f"Dataset audit saved to: {out_path}")
    print(f"Train: {train_res['total_images']} imgs | Corrupted: {train_res['corrupted_count']} | Imbalance: {train_res['imbalance_ratio']}x | Internal dups: {train_res['internal_duplicate_extra_files']}")
    print(f"Test:  {test_res['total_images']} imgs | Corrupted: {test_res['corrupted_count']} | Imbalance: {test_res['imbalance_ratio']}x | Internal dups: {test_res['internal_duplicate_extra_files']}")
    print(f"Leakage -> Filename overlap: {len(name_leakage)} | Exact SHA-256 overlap: {len(hash_leakage)}")
    print(f"Train grades: {train_res['grade_counts']}")
    print(f"Test grades:  {test_res['grade_counts']}")


if __name__ == "__main__":
    main()
