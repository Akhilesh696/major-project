"""
Phase 7: MLOps Experiment Tracking (MLflow), Prediction Monitoring & Data Drift Detection.
"""
import os
from datetime import datetime, timezone
from typing import Any, Dict, Optional
import numpy as np
import pandas as pd
from database import get_connection

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MLRUNS_URI = "file:///" + os.path.join(BACKEND_DIR, "mlruns").replace("\\", "/")


def log_mlflow_run(
    experiment_name: str,
    run_name: str,
    params: Dict[str, Any],
    metrics: Dict[str, float],
    tags: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Log experiment parameters & validation metrics to MLflow if installed, plus local JSONL audit log."""
    import json
    import uuid

    entry = {
        "runId": uuid.uuid4().hex[:12],
        "experiment": experiment_name,
        "runName": run_name,
        "params": params,
        "metrics": {k: float(v) for k, v in metrics.items() if v is not None},
        "tags": tags or {},
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    log_file = os.path.join(BACKEND_DIR, "ml", "reports", "mlops_experiments.jsonl")
    os.makedirs(os.path.dirname(log_file), exist_ok=True)
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")

    try:
        import mlflow
        mlflow.set_tracking_uri(MLRUNS_URI)
        mlflow.set_experiment(experiment_name)
        with mlflow.start_run(run_name=run_name) as run:
            for k, v in params.items():
                mlflow.log_param(k, v)
            for k, v in metrics.items():
                if v is not None:
                    mlflow.log_metric(k, float(v))
            if tags:
                mlflow.set_tags(tags)
            return {"logged": True, "backend": "mlflow+jsonl", "runId": run.info.run_id, "trackingUri": MLRUNS_URI}
    except Exception as exc:
        return {"logged": True, "backend": "local_jsonl", "runId": entry["runId"], "mlflowNote": str(exc)}


def detect_market_price_drift(crop_name: str = "Tomato", state: str = "Karnataka") -> Dict[str, Any]:
    """Compare recent 30-day modal price distribution against earlier baseline for data drift."""
    conn = get_connection()
    try:
        df = pd.read_sql_query(
            "SELECT priceDate, modalPrice FROM market_prices WHERE cropName = ? AND state = ? ORDER BY priceDate ASC",
            conn,
            params=[crop_name, state],
        )
    finally:
        conn.close()

    if len(df) < 40:
        return {"status": "insufficient_data", "cropName": crop_name, "records": int(len(df))}

    recent = df.tail(30)["modalPrice"].values
    baseline = df.iloc[:-30]["modalPrice"].values
    base_mean = float(np.mean(baseline))
    base_std = float(np.std(baseline)) or 1.0
    rec_mean = float(np.mean(recent))
    z_shift = round(abs(rec_mean - base_mean) / base_std, 3)
    drift_detected = z_shift >= 1.5

    return {
        "status": "ok",
        "cropName": crop_name,
        "state": state,
        "baselineMeanInrKg": round(base_mean, 2),
        "baselineStdInrKg": round(base_std, 2),
        "recent30MeanInrKg": round(rec_mean, 2),
        "zShift": z_shift,
        "driftDetected": drift_detected,
        "checkedAt": datetime.now(timezone.utc).isoformat(),
    }


def get_prediction_monitoring_stats() -> Dict[str, Any]:
    """Summarize logged ML predictions and confidence distribution from SQLite."""
    conn = get_connection()
    try:
        total = conn.execute("SELECT COUNT(*) FROM ml_predictions").fetchone()[0]
        low_conf = conn.execute("SELECT COUNT(*) FROM ml_predictions WHERE lowConfidence = 1").fetchone()[0]
        avg_conf_row = conn.execute("SELECT AVG(confidence) FROM ml_predictions").fetchone()[0]
        by_grade = conn.execute(
            "SELECT qualityGrade, COUNT(*) as cnt FROM ml_predictions GROUP BY qualityGrade"
        ).fetchall()
        return {
            "totalPredictionsLogged": int(total),
            "lowConfidenceCount": int(low_conf),
            "averageConfidencePct": round(float(avg_conf_row), 2) if avg_conf_row is not None else None,
            "gradeDistribution": {r["qualityGrade"]: int(r["cnt"]) for r in by_grade if r["qualityGrade"]},
        }
    finally:
        conn.close()
