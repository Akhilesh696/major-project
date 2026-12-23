"""
Module 5: Trained Agricultural Price Prediction Service (Tabular Regression).
Replaces rule-based pricing with models trained on real AGMARKNET historical data (54,797 rows).
Evaluates RandomForest, XGBoost, GradientBoosting (and LightGBM when installed) on chronological splits
using MAE, RMSE, R², and MAPE, and explains predictions via SHAP.
"""
import json
import os
import pickle
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from xgboost import XGBRegressor

from database import get_connection
from ml.registry import GRADE_PRICE_MULTIPLIERS
from services.explainability import explain_tabular_shap

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_PATH = os.path.join(BACKEND_DIR, "ml", "models", "price_predictor_tabular.pkl")
REPORT_PATH = os.path.join(BACKEND_DIR, "ml", "reports", "eval_price_predictor.json")

_CACHED_BUNDLE: Optional[Dict[str, Any]] = None


def _build_tabular_dataset() -> pd.DataFrame:
    conn = get_connection()
    try:
        df = pd.read_sql_query(
            """
            SELECT cropName, marketId, marketName, district, state, priceDate,
                   minPrice, maxPrice, modalPrice, arrivalQuantity
            FROM market_prices
            ORDER BY priceDate ASC
            """,
            conn,
        )
    finally:
        conn.close()

    if df.empty:
        return df

    df["priceDate"] = pd.to_datetime(df["priceDate"])
    df = df.sort_values(["cropName", "marketId", "priceDate"]).reset_index(drop=True)
    df["roll7_modal"] = df.groupby(["cropName", "marketId"])["modalPrice"].transform(
        lambda s: s.shift(1).rolling(7, min_periods=1).mean()
    )
    df["roll7_modal"] = df["roll7_modal"].fillna(df["modalPrice"])
    df["cropCode"] = df["cropName"].astype("category").cat.codes
    df["marketCode"] = df["marketId"].astype("category").cat.codes
    df["month"] = df["priceDate"].dt.month
    df["dow"] = df["priceDate"].dt.dayofweek
    df["arrivalQty"] = df["arrivalQuantity"].fillna(0.0)
    return df


def train_and_evaluate_price_predictor() -> Dict[str, Any]:
    """Train and evaluate tabular regression models chronologically on AGMARKNET records."""
    df = _build_tabular_dataset()
    if len(df) < 100:
        return {"status": "insufficient_data", "records": int(len(df))}

    crop_cats = list(df["cropName"].astype("category").cat.categories)
    market_cats = list(df["marketId"].astype("category").cat.categories)
    feature_cols = ["cropCode", "marketCode", "month", "dow", "roll7_modal", "arrivalQty"]

    # Chronological 80/20 split by date
    split_idx = int(len(df.sort_values("priceDate")) * 0.80)
    df_sorted = df.sort_values("priceDate").reset_index(drop=True)
    train_df = df_sorted.iloc[:split_idx]
    test_df = df_sorted.iloc[split_idx:]

    X_train, y_train = train_df[feature_cols].values, train_df["modalPrice"].values
    X_test, y_test = test_df[feature_cols].values, test_df["modalPrice"].values

    candidates: Dict[str, Any] = {
        "RandomForest": RandomForestRegressor(n_estimators=100, max_depth=10, random_state=42, n_jobs=-1),
        "GradientBoosting": GradientBoostingRegressor(n_estimators=100, max_depth=4, learning_rate=0.06, random_state=42),
        "XGBoost": XGBRegressor(n_estimators=120, max_depth=5, learning_rate=0.06, subsample=0.9, random_state=42, verbosity=0),
    }
    try:
        from lightgbm import LGBMRegressor
        candidates["LightGBM"] = LGBMRegressor(n_estimators=120, max_depth=6, learning_rate=0.06, random_state=42, verbose=-1)
    except ImportError:
        pass

    eval_results: Dict[str, Dict[str, float]] = {}
    trained: Dict[str, Any] = {}
    for name, mdl in candidates.items():
        mdl.fit(X_train, y_train)
        preds = mdl.predict(X_test)
        mae = float(mean_absolute_error(y_test, preds))
        rmse = float(root_mean_squared_error(y_test, preds))
        r2 = float(r2_score(y_test, preds))
        nz = y_test > 0
        mape = float(np.mean(np.abs((y_test[nz] - preds[nz]) / y_test[nz])) * 100.0) if nz.any() else 0.0
        eval_results[name] = {
            "mae": round(mae, 3),
            "rmse": round(rmse, 3),
            "r2": round(r2, 4),
            "mape": round(mape, 2),
        }
        trained[name] = mdl

    best_name = min(eval_results.keys(), key=lambda k: eval_results[k]["rmse"])
    best_model = trained[best_name]
    best_metrics = eval_results[best_name]

    # Refit best model on full dataset
    best_model.fit(df_sorted[feature_cols].values, df_sorted["modalPrice"].values)

    bundle = {
        "model": best_model,
        "modelName": best_name,
        "modelVersion": "2.0.0",
        "featureCols": feature_cols,
        "cropCats": crop_cats,
        "marketCats": market_cats,
        "metrics": best_metrics,
        "evaluation": eval_results,
        "trainedRecords": int(len(df_sorted)),
        "trainedAt": datetime.now(timezone.utc).isoformat(),
    }
    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    with open(MODEL_PATH, "wb") as f:
        pickle.dump(bundle, f)

    report = {
        "bestModel": best_name,
        "modelVersion": "2.0.0",
        "trainedRecords": int(len(df_sorted)),
        "trainSamples": int(len(train_df)),
        "testSamples": int(len(test_df)),
        "bestMetrics": best_metrics,
        "evaluation": eval_results,
        "trainedAt": bundle["trainedAt"],
    }
    os.makedirs(os.path.dirname(REPORT_PATH), exist_ok=True)
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    global _CACHED_BUNDLE
    _CACHED_BUNDLE = bundle
    return report


def _load_bundle() -> Dict[str, Any]:
    global _CACHED_BUNDLE
    if _CACHED_BUNDLE is not None:
        return _CACHED_BUNDLE
    if os.path.exists(MODEL_PATH):
        with open(MODEL_PATH, "rb") as f:
            _CACHED_BUNDLE = pickle.load(f)
            return _CACHED_BUNDLE
    train_and_evaluate_price_predictor()
    return _CACHED_BUNDLE


def predict_crop_price(
    crop_name: str = "Tomato",
    quality_grade: str = "A",
    market_id: Optional[str] = None,
    state: str = "Karnataka",
) -> Dict[str, Any]:
    """Predict price/kg with expected market range, uncertainty interval, and SHAP factors."""
    bundle = _load_bundle()
    conn = get_connection()
    try:
        sql = "SELECT marketId, marketName, modalPrice, arrivalQuantity, priceDate FROM market_prices WHERE LOWER(cropName) = LOWER(?)"
        params: list = [crop_name]
        if market_id:
            sql += " AND marketId = ?"
            params.append(market_id)
        elif state:
            sql += " AND state = ?"
            params.append(state)
        sql += " ORDER BY priceDate DESC LIMIT 14"
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    if not rows:
        return {
            "status": "insufficient_data",
            "cropName": crop_name,
            "qualityGrade": quality_grade,
            "message": f"No historical market records found for {crop_name}.",
        }

    latest = dict(rows[0])
    roll7 = float(np.mean([float(r["modalPrice"]) for r in rows[:7]]))
    arr_qty = float(latest.get("arrivalQuantity") or 0.0)
    now = datetime.now(timezone.utc)

    crop_code = bundle["cropCats"].index(crop_name) if crop_name in bundle["cropCats"] else 0
    mkt_code = bundle["marketCats"].index(latest["marketId"]) if latest["marketId"] in bundle["marketCats"] else 0

    X_row = np.array([[crop_code, mkt_code, now.month, now.weekday(), roll7, arr_qty]], dtype=float)
    base_pred = max(1.0, float(bundle["model"].predict(X_row)[0]))

    grade_mult = GRADE_PRICE_MULTIPLIERS.get(quality_grade, 1.0 if quality_grade != "Unacceptable" else 0.0)
    final_price = round(base_pred * grade_mult, 2)
    rmse = float(bundle["metrics"].get("rmse", 2.0))
    low_range = max(0.5, round(final_price - 1.5 * rmse, 2))
    high_range = round(final_price + 1.5 * rmse, 2)

    shap_factors = explain_tabular_shap(bundle["model"], X_row, bundle["featureCols"])

    return {
        "status": "ok",
        "cropName": crop_name,
        "qualityGrade": quality_grade,
        "selectedMarket": latest["marketName"],
        "marketId": latest["marketId"],
        "latestHistoricalDate": latest["priceDate"],
        "predictedPricePerKg": final_price,
        "expectedMarketRange": {"minInrKg": low_range, "maxInrKg": high_range},
        "modelName": bundle["modelName"],
        "modelVersion": bundle["modelVersion"],
        "modelMetrics": bundle["metrics"],
        "topInfluencingFactors": shap_factors,
        "predictionDate": now.strftime("%Y-%m-%d"),
    }
