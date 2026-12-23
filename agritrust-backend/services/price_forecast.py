"""
Phase 8 Step 5 & Step 6: Multi-Vegetable 7-Day Time-Series Price Forecasting.
- Strict chronological train/test split (no random splitting)
- Lag, rolling-average, seasonal, and arrival features
- Experiments across: Lag-1 Baseline, LinearRegression, RandomForestRegressor, XGBRegressor
- Evaluates MAE, RMSE, MAPE, R2; picks best model by lowest test RMSE
- Generates Actual-vs-Predicted charts + 7-day forecast with uncertainty bounds
- Returns status='insufficient_data' when < 14 daily points are available
"""
import os
import json
import math
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional, List

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, root_mean_squared_error, r2_score
from xgboost import XGBRegressor
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from database import get_connection

logger = logging.getLogger(__name__)

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKET_REPORTS_DIR = os.path.join(BACKEND_DIR, "ml", "reports", "market")
MODEL_VERSION = "2.0.0"


def _load_daily_series(crop_name: str, market_id: Optional[str] = None, state: Optional[str] = "Karnataka") -> pd.DataFrame:
    conn = get_connection()
    try:
        sql = "SELECT priceDate, modalPrice, arrivalQuantity, source FROM market_prices WHERE cropName = ?"
        params: list = [crop_name]
        if market_id:
            sql += " AND marketId = ?"
            params.append(market_id)
        elif state:
            sql += " AND state = ?"
            params.append(state)
        sql += " ORDER BY priceDate ASC"
        df = pd.read_sql_query(sql, conn, params=params)
    finally:
        conn.close()

    if df.empty:
        return df

    df["priceDate"] = pd.to_datetime(df["priceDate"])
    daily = df.groupby("priceDate").agg(
        modalPrice=("modalPrice", "mean"),
        arrivalQuantity=("arrivalQuantity", "sum"),
        source=("source", "first"),
    ).reset_index().sort_values("priceDate")
    return daily


def _build_features(daily: pd.DataFrame) -> pd.DataFrame:
    d = daily.copy()
    d["lag_1"] = d["modalPrice"].shift(1)
    d["lag_2"] = d["modalPrice"].shift(2)
    d["lag_3"] = d["modalPrice"].shift(3)
    d["lag_7"] = d["modalPrice"].shift(7)
    d["roll_mean_7"] = d["modalPrice"].shift(1).rolling(7, min_periods=2).mean()
    d["roll_std_7"] = d["modalPrice"].shift(1).rolling(7, min_periods=2).std().fillna(0.0)
    d["ema_7"] = d["modalPrice"].shift(1).ewm(span=7, adjust=False).mean()
    d["momentum_3"] = (d["lag_1"] - d["lag_3"]).fillna(0.0)
    dow = d["priceDate"].dt.dayofweek
    month = d["priceDate"].dt.month
    d["dow_sin"] = np.sin(2 * np.pi * dow / 7.0)
    d["dow_cos"] = np.cos(2 * np.pi * dow / 7.0)
    d["month_sin"] = np.sin(2 * np.pi * month / 12.0)
    d["month_cos"] = np.cos(2 * np.pi * month / 12.0)
    d["arr_lag_1"] = d["arrivalQuantity"].shift(1).fillna(0.0)
    return d.dropna().reset_index(drop=True)


def _eval_metrics(y_true, y_pred) -> Dict[str, Optional[float]]:
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(root_mean_squared_error(y_true, y_pred))
    nonzero = np.array(y_true) > 0
    mape = float(np.mean(np.abs((np.array(y_true)[nonzero] - np.array(y_pred)[nonzero]) / np.array(y_true)[nonzero])) * 100.0) if nonzero.any() else None
    r2 = float(r2_score(y_true, y_pred)) if len(y_true) >= 2 else None
    return {
        "mae": round(mae, 3),
        "rmse": round(rmse, 3),
        "mape": round(mape, 2) if mape is not None else None,
        "r2": round(r2, 4) if r2 is not None else None,
    }


def train_and_forecast_7_days(
    crop_name: str,
    market_id: Optional[str] = None,
    state: Optional[str] = "Karnataka",
    save_chart: bool = True,
    persist_db: bool = True,
) -> Dict[str, Any]:
    daily = _load_daily_series(crop_name, market_id=market_id, state=state)
    if daily.empty or len(daily) < 14:
        return {
            "status": "insufficient_data",
            "cropName": crop_name,
            "marketId": market_id or f"STATE-{state or 'ALL'}",
            "availableDays": int(len(daily)),
            "minimumRequiredDays": 14,
            "message": f"Insufficient historical price data for {crop_name} (need >= 14 days, found {len(daily)}).",
        }

    feat_df = _build_features(daily)
    if len(feat_df) < 10:
        return {
            "status": "insufficient_data",
            "cropName": crop_name,
            "marketId": market_id or f"STATE-{state or 'ALL'}",
            "availableDays": int(len(daily)),
            "minimumRequiredDays": 14,
            "message": "Insufficient feature rows after lag window.",
        }

    feature_cols = [
        "lag_1", "lag_2", "lag_3", "lag_7", "roll_mean_7", "roll_std_7",
        "ema_7", "momentum_3", "dow_sin", "dow_cos", "month_sin", "month_cos", "arr_lag_1",
    ]
    split_idx = max(5, int(len(feat_df) * 0.80))
    train_df = feat_df.iloc[:split_idx]
    test_df = feat_df.iloc[split_idx:]

    X_train, y_train = train_df[feature_cols].values, train_df["modalPrice"].values
    X_test, y_test = test_df[feature_cols].values, test_df["modalPrice"].values

    # 1. Baseline (Lag-1 Persistence)
    base_preds = test_df["lag_1"].values
    eval_table = {"Baseline_Lag1": _eval_metrics(y_test, base_preds)}

    candidates = {
        "LinearRegression": LinearRegression(),
        "Ridge": Ridge(alpha=5.0),
        "RandomForest": RandomForestRegressor(n_estimators=160, max_depth=8, random_state=42),
        "GradientBoosting": GradientBoostingRegressor(n_estimators=140, max_depth=3, learning_rate=0.05, random_state=42),
        "XGBoost": XGBRegressor(n_estimators=160, max_depth=4, learning_rate=0.05, subsample=0.9, colsample_bytree=0.9, random_state=42, verbosity=0),
    }

    trained_models = {}
    test_preds_map = {"Baseline_Lag1": base_preds}

    for name, mdl in candidates.items():
        mdl.fit(X_train, y_train)
        preds = mdl.predict(X_test)
        eval_table[name] = _eval_metrics(y_test, preds)
        trained_models[name] = mdl
        test_preds_map[name] = preds

    # Top-2 Weighted Ensemble
    ranked_single = sorted(trained_models.keys(), key=lambda k: eval_table[k]["rmse"])
    m1_name, m2_name = ranked_single[0], ranked_single[1]
    ens_preds = 0.6 * test_preds_map[m1_name] + 0.4 * test_preds_map[m2_name]
    eval_table["Ensemble_Top2"] = _eval_metrics(y_test, ens_preds)
    test_preds_map["Ensemble_Top2"] = ens_preds

    # Select best ML model (including Ensemble_Top2) by lowest RMSE on chronological test set
    all_keys = list(trained_models.keys()) + ["Ensemble_Top2"]
    best_name = min(all_keys, key=lambda k: eval_table[k]["rmse"])
    best_metrics = eval_table[best_name]
    residuals = y_test - test_preds_map[best_name]
    residual_std = float(np.std(residuals)) if len(residuals) > 1 else float(best_metrics["rmse"])

    if save_chart:
        os.makedirs(MARKET_REPORTS_DIR, exist_ok=True)
        slug = crop_name.lower().replace(" ", "_")
        plt.figure(figsize=(8, 4))
        plt.plot(test_df["priceDate"], y_test, label="Actual Modal Price", marker="o", markersize=3)
        plt.plot(test_df["priceDate"], test_preds_map[best_name], label=f"Predicted ({best_name})", linestyle="--")
        plt.title(f"{crop_name} — Actual vs Predicted ({best_name}, RMSE={best_metrics['rmse']})")
        plt.ylabel("INR / kg")
        plt.legend()
        plt.grid(True, alpha=0.3)
        plt.tight_layout()
        plt.savefig(os.path.join(MARKET_REPORTS_DIR, f"{slug}_actual_vs_predicted.png"), dpi=120)
        plt.close()

    # Refit selected model(s) on full series for forward 7-day recursive forecasting
    X_full, y_full = feat_df[feature_cols].values, feat_df["modalPrice"].values
    if best_name == "Ensemble_Top2":
        trained_models[m1_name].fit(X_full, y_full)
        trained_models[m2_name].fit(X_full, y_full)
    else:
        trained_models[best_name].fit(X_full, y_full)

    history_prices = list(daily["modalPrice"].values)
    last_date = daily["priceDate"].max()
    last_arrival = float(daily["arrivalQuantity"].iloc[-1] or 0.0)
    latest_price = round(float(history_prices[-1]), 2)
    hist_mean = round(float(np.mean(history_prices)), 2)
    source_name = str(daily["source"].iloc[-1])

    forecast_days: List[Dict[str, Any]] = []
    for day_idx in range(1, 8):
        f_date = last_date + timedelta(days=day_idx)
        lag1 = history_prices[-1]
        lag2 = history_prices[-2] if len(history_prices) >= 2 else lag1
        lag3 = history_prices[-3] if len(history_prices) >= 3 else lag2
        lag7 = history_prices[-7] if len(history_prices) >= 7 else history_prices[0]
        win = history_prices[-7:]
        rm7 = float(np.mean(win))
        rs7 = float(np.std(win))
        ema7 = float(pd.Series(history_prices[-14:]).ewm(span=7, adjust=False).mean().iloc[-1])
        mom3 = float(lag1 - lag3)
        dow_sin = math.sin(2 * math.pi * f_date.dayofweek / 7.0)
        dow_cos = math.cos(2 * math.pi * f_date.dayofweek / 7.0)
        month_sin = math.sin(2 * math.pi * f_date.month / 12.0)
        month_cos = math.cos(2 * math.pi * f_date.month / 12.0)
        row_x = np.array([[lag1, lag2, lag3, lag7, rm7, rs7, ema7, mom3, dow_sin, dow_cos, month_sin, month_cos, last_arrival]])
        if best_name == "Ensemble_Top2":
            raw_pred = 0.6 * float(trained_models[m1_name].predict(row_x)[0]) + 0.4 * float(trained_models[m2_name].predict(row_x)[0])
        else:
            raw_pred = float(trained_models[best_name].predict(row_x)[0])
        pred_val = max(0.5, raw_pred)
        # Uncertainty widens gently with horizon
        band = 1.96 * residual_std * math.sqrt(day_idx)
        lower_b = max(0.5, round(pred_val - band, 2))
        upper_b = round(pred_val + band, 2)
        pred_rounded = round(pred_val, 2)

        delta = pred_rounded - latest_price
        trend = "Rising" if delta > 0.5 else ("Falling" if delta < -0.5 else "Stable")

        forecast_days.append({
            "day": day_idx,
            "predictionDate": f_date.strftime("%Y-%m-%d"),
            "forecastPrice": pred_rounded,
            "lowerBound": lower_b,
            "upperBound": upper_b,
            "trend": trend,
        })
        history_prices.append(pred_val)

    mkt_key = market_id or f"STATE-{state or 'ALL'}"
    freshness_date = last_date.strftime("%Y-%m-%d")
    age_days = (datetime.now(timezone.utc).date() - last_date.date()).days

    if persist_db:
        conn = get_connection()
        try:
            conn.execute("DELETE FROM market_forecasts WHERE cropName = ? AND marketId = ?", (crop_name, mkt_key))
            for fd in forecast_days:
                conn.execute(
                    """
                    INSERT INTO market_forecasts
                      (cropName, marketId, modelName, modelVersion, mae, rmse, mape, r2,
                       forecastDate, dayIndex, predictedPrice, lowerBound, upperBound, trend, dataFreshnessDate)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        crop_name, mkt_key, best_name, MODEL_VERSION,
                        best_metrics["mae"], best_metrics["rmse"], best_metrics["mape"], best_metrics["r2"],
                        fd["predictionDate"], fd["day"], fd["forecastPrice"], fd["lowerBound"], fd["upperBound"],
                        fd["trend"], freshness_date,
                    ),
                )
            conn.commit()
        finally:
            conn.close()

    return {
        "status": "ok",
        "cropName": crop_name,
        "marketId": mkt_key,
        "state": state,
        "historicalModalMean": hist_mean,
        "latestAvailablePrice": latest_price,
        "latestPriceDate": freshness_date,
        "dataAgeDays": age_days,
        "staleDataWarning": age_days > 7,
        "source": source_name,
        "selectedModel": best_name,
        "modelVersion": MODEL_VERSION,
        "evaluation": eval_table,
        "bestModelMetrics": best_metrics,
        "forecast": forecast_days,
        "disclaimer": "Statistical forecast based on historical mandi data; not a guaranteed selling price.",
    }
