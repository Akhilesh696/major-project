"""
Module 8: Data-Backed Crop Recommendation Service.
Analyzes historical AGMARKNET prices, seasonal averages, and nearby markets
to recommend suitable crops with explicit reasons.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List
import pandas as pd
from database import get_connection


def recommend_crops_for_farmer(
    state: str = "Karnataka",
    month: int = None,
    limit: int = 5,
) -> Dict[str, Any]:
    """Recommend crops based on real historical modal price, stability, and arrival volume."""
    target_month = month or datetime.now(timezone.utc).month
    conn = get_connection()
    try:
        df = pd.read_sql_query(
            """
            SELECT cropName, marketName, priceDate, modalPrice, arrivalQuantity
            FROM market_prices
            WHERE state = ?
            """,
            conn,
            params=[state],
        )
    finally:
        conn.close()

    if df.empty:
        return {
            "status": "insufficient_data",
            "state": state,
            "recommendations": [],
            "message": f"No market price records available for {state}.",
        }

    df["priceDate"] = pd.to_datetime(df["priceDate"])
    df["month"] = df["priceDate"].dt.month
    seasonal = df[df["month"] == target_month]
    use_df = seasonal if not seasonal.empty else df

    grouped = (
        use_df.groupby("cropName")
        .agg(
            meanModalPrice=("modalPrice", "mean"),
            priceStd=("modalPrice", "std"),
            totalRecords=("modalPrice", "count"),
            marketsCovered=("marketName", "nunique"),
        )
        .reset_index()
    )
    grouped["priceStd"] = grouped["priceStd"].fillna(0.0)
    grouped["stabilityScore"] = (grouped["meanModalPrice"] - 0.25 * grouped["priceStd"]).round(2)
    grouped = grouped.sort_values("stabilityScore", ascending=False).head(limit)

    recs: List[Dict[str, Any]] = []
    for _, r in grouped.iterrows():
        crop = r["cropName"]
        mean_p = round(float(r["meanModalPrice"]), 2)
        std_p = round(float(r["priceStd"]), 2)
        mkts = int(r["marketsCovered"])
        recs.append({
            "cropName": crop,
            "expectedModalPriceInrPerKg": mean_p,
            "priceVolatilityStd": std_p,
            "marketsCovered": mkts,
            "historicalRecords": int(r["totalRecords"]),
            "reason": (
                f"{crop} shows a seasonal mean modal price of ₹{mean_p}/kg (volatility σ=₹{std_p}/kg) "
                f"across {mkts} {state} APMC markets in month {target_month}."
            ),
        })

    return {
        "status": "ok",
        "state": state,
        "targetMonth": target_month,
        "recommendations": recs,
        "disclaimer": "Recommendations reflect historical AGMARKNET price stability; verify local soil & weather suitability.",
    }
