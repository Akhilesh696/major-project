# Dataset Cleaning Report

Original datasets are preserved read-only; duplicates are excluded from processed splits without deleting source files.

- **Tomato (FGrade) Scanned:** 6397 images
- **Invalid/Corrupted Images:** 0
- **Too-Small Images (<32x32):** 0
- **Exact SHA-256 Duplicates Excluded:** 5
- **Near-Duplicates (dHash) Grouped:** 126 (grouped before splitting to prevent leakage)
- **Unique Clean Images:** 6392

All other 19 vegetables: `0` local images present (`pending_dataset`).
