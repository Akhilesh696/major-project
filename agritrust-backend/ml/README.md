# AgriTrust ML Engine (Phase 2)

Multi-vegetable quality grading engine for AgriTrust ML, grading produce into **Fresh** (Grade A), **Moderate** (Grade B), and **Spoiled** (Grade C).

## Directory Structure
- `ml/audit_datasets.py`: Non-destructive dataset audit (image integrity, resolution/mode stats, SHA-256 duplicate detection, train/test leakage check). Outputs `ml/reports/dataset_audit_report.json`.
- `ml/model.py`:
  - `TomatoClassifierCNN`: Legacy 10-class baseline CNN (`128x128`).
  - `TomatoTransferClassifier`: 10-class MobileNetV3-Small transfer model (`224x224`).
  - `TomatoQualityClassifier`: Unified 3-class (`Fresh`, `Moderate`, `Spoiled`) transfer-learning classifier supporting `mobilenet_v3_small`, `efficientnet_b0`, and `resnet50`.
- `ml/registry.py`: 20-vegetable configuration registry (`Tomato` active; 19 other vegetables explicitly marked `pending_model_training` until validated datasets are provided).
- `ml/train_experiments.py`: Trains & evaluates `mobilenet_v3_small`, `efficientnet_b0`, and `resnet50` with pretrained weights, top-block fine-tuning, `WeightedRandomSampler` (no duplicate loss weights), `ReduceLROnPlateau`, early stopping, and Matplotlib curve/confusion-matrix generation.
- `ml/models/`: Saved `.pth` checkpoints and metadata JSONs (existing `tomato_classifier.pth` is never overwritten).
- `ml/reports/`: Dataset audit report, evaluation JSONs, accuracy/loss curves, and confusion matrices.

## FastAPI Endpoints (`/api/ml`)
- `GET /api/ml/crops`: Lists all 20 registered vegetables, their training status, and available models.
- `GET /api/ml/predictions`: Lists persisted prediction history from SQLite (`ml_predictions`).
- `POST /api/ml/analyze`: Accepts `image` + `cropType` (+ optional `modelName`, `batchId`), validates crop support, runs inference, flags low confidence (`< 60%`), and persists the prediction.
