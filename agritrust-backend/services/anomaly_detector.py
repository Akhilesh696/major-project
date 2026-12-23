"""
Module 9: Anomaly Detection Service (Isolation Forest).
Detects abnormal market prices, suspicious order amounts, and unusual ML predictions.
"""
import json
import os
from typing import Any, Dict
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from database import get_connection

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORT_PATH = os.path.join(BACKEND_DIR, "ml", "reports", "eval_anomaly_detector.json")


def run_anomaly_scan(contamination: float = 0.02) -> Dict[str, Any]:
    """Run Isolation Forest across market_prices, orders, and ml_predictions."""
    conn = get_connection()
    try:
        mkt_df = pd.read_sql_query(
            "SELECT id, cropName, marketName, priceDate, minPrice, maxPrice, modalPrice FROM market_prices ORDER BY id DESC LIMIT 5000",
            conn,
        )
        ord_df = pd.read_sql_query(
            "SELECT orderId, batchId, cropType, quantity, pricePerUnit, totalAmount, status FROM orders",
            conn,
        )
        ml_df = pd.read_sql_query(
            "SELECT predictionId, cropName, qualityGrade, confidence, predictedPrice FROM ml_predictions",
            conn,
        )
    finally:
        conn.close()

    result: Dict[str, Any] = {"status": "ok", "contamination": contamination}

    # 1. Market Price Anomalies
    if len(mkt_df) >= 20:
        X_mkt = mkt_df[["minPrice", "maxPrice", "modalPrice"]].fillna(0.0).values
        iso_mkt = IsolationForest(contamination=contamination, random_state=42)
        labels = iso_mkt.fit_predict(X_mkt)
        mkt_df["anomaly"] = labels
        anoms = mkt_df[mkt_df["anomaly"] == -1].head(10)
        result["marketPriceAnomalies"] = {
            "scannedRecords": int(len(mkt_df)),
            "anomalyCount": int((labels == -1).sum()),
            "samples": anoms[["cropName", "marketName", "priceDate", "modalPrice"]].to_dict(orient="records"),
        }
    else:
        result["marketPriceAnomalies"] = {"scannedRecords": int(len(mkt_df)), "anomalyCount": 0, "samples": []}

    # 2. Order Transaction Anomalies
    if len(ord_df) >= 10:
        X_ord = ord_df[["quantity", "pricePerUnit", "totalAmount"]].fillna(0.0).values
        iso_ord = IsolationForest(contamination=min(0.1, contamination * 2), random_state=42)
        o_labels = iso_ord.fit_predict(X_ord)
        ord_anoms = ord_df[o_labels == -1].head(5)
        result["orderAnomalies"] = {
            "scannedRecords": int(len(ord_df)),
            "anomalyCount": int((o_labels == -1).sum()),
            "samples": ord_anoms[["orderId", "cropType", "quantity", "totalAmount"]].to_dict(orient="records"),
        }
    else:
        result["orderAnomalies"] = {"scannedRecords": int(len(ord_df)), "anomalyCount": int(len(ord_df[ord_df["totalAmount"] <= 0])), "samples": []}

    # 3. ML Prediction Confidence Anomalies
    if len(ml_df) >= 10:
        X_ml = ml_df[["confidence", "predictedPrice"]].fillna(0.0).values
        iso_ml = IsolationForest(contamination=min(0.1, contamination * 2), random_state=42)
        m_labels = iso_ml.fit_predict(X_ml)
        ml_anoms = ml_df[m_labels == -1].head(5)
        result["mlPredictionAnomalies"] = {
            "scannedRecords": int(len(ml_df)),
            "anomalyCount": int((m_labels == -1).sum()),
            "samples": ml_anoms[["predictionId", "cropName", "qualityGrade", "confidence"]].to_dict(orient="records"),
        }
    else:
        low_conf = ml_df[ml_df["confidence"] < 60.0] if not ml_df.empty else ml_df
        result["mlPredictionAnomalies"] = {
            "scannedRecords": int(len(ml_df)),
            "anomalyCount": int(len(low_conf)),
            "samples": low_conf[["predictionId", "cropName", "qualityGrade", "confidence"]].head(5).to_dict(orient="records") if not low_conf.empty else [],
        }

    os.makedirs(os.path.dirname(REPORT_PATH), exist_ok=True)
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, default=str)

    return result
