"""
Module 7: Crop Demand Forecasting Service.
Analyzes historical buyer orders + AGMARKNET arrival quantities and seasonal patterns.
"""
from typing import Any, Dict, List
import pandas as pd
from database import get_connection


def forecast_crop_demand(crop_name: str = "Tomato", state: str = "Karnataka") -> Dict[str, Any]:
    """Analyze historical orders and market arrivals to estimate seasonal demand trends."""
    conn = get_connection()
    try:
        orders_df = pd.read_sql_query(
            "SELECT cropType, quantity, totalAmount, status, createdAt FROM orders WHERE LOWER(cropType) = LOWER(?)",
            conn,
            params=[crop_name],
        )
        market_df = pd.read_sql_query(
            """
            SELECT priceDate, modalPrice, arrivalQuantity
            FROM market_prices
            WHERE LOWER(cropName) = LOWER(?) AND state = ?
            ORDER BY priceDate ASC
            """,
            conn,
            params=[crop_name, state],
        )
    finally:
        conn.close()

    total_ordered_kg = round(float(orders_df["quantity"].sum()), 2) if not orders_df.empty else 0.0
    order_count = int(len(orders_df))

    if market_df.empty:
        return {
            "status": "insufficient_data",
            "cropName": crop_name,
            "state": state,
            "platformOrderCount": order_count,
            "platformOrderedKg": total_ordered_kg,
            "message": f"No market arrival records found for {crop_name} in {state}.",
        }

    market_df["priceDate"] = pd.to_datetime(market_df["priceDate"])
    market_df["month"] = market_df["priceDate"].dt.month
    monthly = (
        market_df.groupby("month")
        .agg(
            avgModalPrice=("modalPrice", "mean"),
            avgArrival=("arrivalQuantity", "mean"),
            records=("modalPrice", "count"),
        )
        .reset_index()
        .sort_values("month")
    )

    recent_30 = market_df.tail(30)
    prev_30 = market_df.iloc[-60:-30] if len(market_df) >= 60 else market_df.head(30)
    recent_arr = float(recent_30["arrivalQuantity"].fillna(0).mean())
    prev_arr = float(prev_30["arrivalQuantity"].fillna(0).mean()) or recent_arr or 1.0
    arr_change_pct = round(((recent_arr - prev_arr) / prev_arr) * 100.0, 2)

    recent_price = float(recent_30["modalPrice"].mean())
    prev_price = float(prev_30["modalPrice"].mean()) or recent_price or 1.0
    price_change_pct = round(((recent_price - prev_price) / prev_price) * 100.0, 2)

    if price_change_pct > 3.0 and arr_change_pct <= 0:
        demand_signal = "Strong Demand / Tight Supply"
    elif price_change_pct < -3.0 and arr_change_pct > 0:
        demand_signal = "High Supply / Softer Prices"
    else:
        demand_signal = "Balanced Market Flow"

    return {
        "status": "ok",
        "cropName": crop_name,
        "state": state,
        "platformOrderCount": order_count,
        "platformOrderedKg": total_ordered_kg,
        "recentAvgArrivalQty": round(recent_arr, 2),
        "arrivalTrendPct": arr_change_pct,
        "priceTrendPct": price_change_pct,
        "demandSignal": demand_signal,
        "seasonalBreakdown": [
            {
                "month": int(r["month"]),
                "avgModalPrice": round(float(r["avgModalPrice"]), 2),
                "avgArrivalQty": round(float(r["avgArrival"] or 0.0), 2),
                "records": int(r["records"]),
            }
            for _, r in monthly.iterrows()
        ],
        "disclaimer": "Demand signals combine platform order volume with APMC arrival proxies; not a direct consumer-demand census.",
    }
