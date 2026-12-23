"""
Phase 8 Step 4 & Step 9: Market Exploratory Data Analysis (EDA) & Arrival Analytics.
Analyzes actual SQLite market_prices data without fabricating consumer demand.
Generates Matplotlib charts in ml/reports/market/.
"""
import os
import json
import logging
from typing import Dict, Any, Optional

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from database import get_connection

logger = logging.getLogger(__name__)

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKET_REPORTS_DIR = os.path.join(BACKEND_DIR, "ml", "reports", "market")


def run_market_eda(crop_name: str, state: Optional[str] = "Karnataka", save_charts: bool = True) -> Dict[str, Any]:
    conn = get_connection()
    try:
        sql = "SELECT * FROM market_prices WHERE cropName = ?"
        params = [crop_name]
        if state:
            sql += " AND state = ?"
            params.append(state)
        sql += " ORDER BY priceDate ASC"
        df = pd.read_sql_query(sql, conn, params=params)
    finally:
        conn.close()

    if df.empty or len(df) < 10:
        return {
            "cropName": crop_name,
            "state": state,
            "status": "insufficient_data",
            "recordCount": int(len(df)),
        }

    df["priceDate"] = pd.to_datetime(df["priceDate"])
    daily = df.groupby("priceDate").agg(
        modalMean=("modalPrice", "mean"),
        minMin=("minPrice", "min"),
        maxMax=("maxPrice", "max"),
        arrivalTotal=("arrivalQuantity", "sum"),
    ).reset_index().sort_values("priceDate")

    weekly = daily.set_index("priceDate")["modalMean"].resample("W").mean().dropna()
    monthly = daily.set_index("priceDate")["modalMean"].resample("ME").mean().dropna()

    market_cmp = df.groupby(["marketId", "marketName", "district"]).agg(
        records=("modalPrice", "count"),
        avgModal=("modalPrice", "mean"),
        minPrice=("minPrice", "min"),
        maxPrice=("maxPrice", "max"),
        latestDate=("priceDate", "max"),
    ).reset_index().sort_values("avgModal", ascending=False)

    mean_p = float(daily["modalMean"].mean())
    std_p = float(daily["modalMean"].std(ddof=0))
    volatility_pct = round((std_p / mean_p) * 100.0, 2) if mean_p > 0 else 0.0
    high_volatility_alert = volatility_pct >= 25.0

    # Arrival vs price correlation (explicitly distinguishing mandi arrivals from consumer demand)
    valid_arr = daily[daily["arrivalTotal"] > 0]
    corr = float(valid_arr["arrivalTotal"].corr(valid_arr["modalMean"])) if len(valid_arr) >= 5 else None
    if corr is not None and np.isnan(corr):
        corr = None

    date_span = max(1, (daily["priceDate"].max() - daily["priceDate"].min()).days + 1)
    missing_days = max(0, date_span - len(daily))

    if save_charts:
        os.makedirs(MARKET_REPORTS_DIR, exist_ok=True)
        slug = crop_name.lower().replace(" ", "_")

        plt.figure(figsize=(8, 4))
        plt.plot(daily["priceDate"], daily["modalMean"], label="Daily Modal Mean (INR/kg)")
        if len(weekly) >= 2:
            plt.plot(weekly.index, weekly.values, linestyle="--", label="Weekly Avg")
        plt.title(f"{crop_name} ({state or 'All India'}) — Daily & Weekly Price Trend")
        plt.ylabel("INR / kg")
        plt.legend()
        plt.grid(True, alpha=0.3)
        plt.tight_layout()
        plt.savefig(os.path.join(MARKET_REPORTS_DIR, f"{slug}_daily_trend.png"), dpi=120)
        plt.close()

        top_mkts = market_cmp.head(8)
        if not top_mkts.empty:
            plt.figure(figsize=(8, 4))
            plt.barh(top_mkts["marketName"][::-1], top_mkts["avgModal"][::-1], color="#16a34a")
            plt.title(f"{crop_name} — Top Markets by Average Modal Price")
            plt.xlabel("Average Modal Price (INR/kg)")
            plt.tight_layout()
            plt.savefig(os.path.join(MARKET_REPORTS_DIR, f"{slug}_market_comparison.png"), dpi=120)
            plt.close()

    return {
        "cropName": crop_name,
        "state": state,
        "status": "ok",
        "recordCount": int(len(df)),
        "uniqueDays": int(len(daily)),
        "missingDaysInSpan": int(missing_days),
        "dateRange": {
            "start": daily["priceDate"].min().strftime("%Y-%m-%d"),
            "end": daily["priceDate"].max().strftime("%Y-%m-%d"),
        },
        "priceStats": {
            "meanModal": round(mean_p, 2),
            "stdModal": round(std_p, 2),
            "minObserved": round(float(df["minPrice"].min()), 2),
            "maxObserved": round(float(df["maxPrice"].max()), 2),
            "volatilityPct": volatility_pct,
            "highVolatilityAlert": high_volatility_alert,
        },
        "arrivalAnalysis": {
            "totalArrivalRecorded": round(float(daily["arrivalTotal"].sum()), 2),
            "priceVsArrivalCorrelation": round(corr, 4) if corr is not None else None,
            "note": "Mandi arrival quantity reflects market supply arrivals, not direct consumer demand.",
        },
        "weeklyTrendTail": [
            {"week": idx.strftime("%Y-%m-%d"), "avgModal": round(float(val), 2)}
            for idx, val in weekly.tail(12).items()
        ],
        "monthlyTrend": [
            {"month": idx.strftime("%Y-%m"), "avgModal": round(float(val), 2)}
            for idx, val in monthly.items()
        ],
        "marketComparison": [
            {
                "marketId": r["marketId"],
                "marketName": r["marketName"],
                "district": r["district"],
                "records": int(r["records"]),
                "avgModal": round(float(r["avgModal"]), 2),
                "minPrice": round(float(r["minPrice"]), 2),
                "maxPrice": round(float(r["maxPrice"]), 2),
                "latestDate": r["latestDate"].strftime("%Y-%m-%d"),
            }
            for _, r in market_cmp.head(15).iterrows()
        ],
    }


def generate_all_eda_reports():
    os.makedirs(MARKET_REPORTS_DIR, exist_ok=True)
    conn = get_connection()
    try:
        crops = [
            r["cropName"]
            for r in conn.execute(
                "SELECT cropName, COUNT(*) as c FROM market_prices GROUP BY cropName HAVING c >= 14"
            ).fetchall()
        ]
    finally:
        conn.close()

    reports = {}
    for c in crops:
        reports[c] = run_market_eda(c, state="Karnataka", save_charts=True)
    with open(os.path.join(MARKET_REPORTS_DIR, "eda_summary.json"), "w", encoding="utf-8") as f:
        json.dump(reports, f, indent=2)
    return reports
