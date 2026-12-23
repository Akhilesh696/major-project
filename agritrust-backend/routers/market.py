"""
Market Intelligence & Forecasting Router — /api/market, /api/forecast, /api/farmer
- GET  /api/market/prices
- GET  /api/market/history
- GET  /api/market/vegetables
- GET  /api/market/markets
- GET  /api/market/analytics
- GET  /api/market/data-status
- GET  /api/market/assistant-summary
- POST /api/market/import-csv
- POST /api/market/compare
- POST /api/market/recommend
- POST /api/farmer/profit-calculator
- GET  /api/forecast/{vegetable}
- GET  /api/forecast/{vegetable}/{market_id}
"""
import io
import logging
from typing import Optional, List
import pandas as pd
from fastapi import APIRouter, HTTPException, Query, UploadFile, File, Form, Depends
from pydantic import BaseModel

from database import get_connection
from routers.auth import get_current_user, require_role
from services.market_etl import run_etl_dataframe, fetch_data_gov_in_agmarknet
from services.market_eda import run_market_eda
from services.price_forecast import train_and_forecast_7_days
from services.market_recommender import (
    calculate_farmer_profit,
    recommend_best_markets,
    build_ai_assistant_summary,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["market"])


class RecommendRequest(BaseModel):
    vegetable: str = "Tomato"
    farmerLat: float = 13.1367
    farmerLng: float = 78.1291
    quantityKg: float = 500.0
    qualityGrade: str = "A"
    state: Optional[str] = "Karnataka"
    transportType: str = "mini_truck"
    packagingCost: float = 0.0
    otherSellingCosts: float = 0.0


class ProfitCalcRequest(BaseModel):
    vegetable: str
    harvestQuantityKg: float
    qualityGrade: str = "A"
    currentMarketPrice: float
    expectedSellingPrice: Optional[float] = None
    transportationCost: float = 0.0
    packagingCost: float = 0.0
    otherExpenses: float = 0.0


class CompareRequest(BaseModel):
    vegetable: str
    marketIds: List[str]
    quantityKg: float = 500.0
    farmerLat: Optional[float] = 13.1367
    farmerLng: Optional[float] = 78.1291


@router.get("/api/market/vegetables")
def list_market_vegetables():
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT mv.cropId, mv.cropName,
                   COUNT(mp.id) as recordCount,
                   MAX(mp.priceDate) as latestDate,
                   ROUND(AVG(mp.modalPrice), 2) as avgModalPrice
              FROM market_vegetables mv
              LEFT JOIN market_prices mp ON mp.cropName = mv.cropName
             GROUP BY mv.cropId, mv.cropName
             ORDER BY mv.cropId ASC
            """
        ).fetchall()
        return {"vegetables": [dict(r) for r in rows]}
    finally:
        conn.close()


@router.get("/api/market/markets")
def list_markets(state: Optional[str] = Query(None), district: Optional[str] = Query(None)):
    conn = get_connection()
    try:
        sql = "SELECT * FROM agricultural_markets WHERE 1=1"
        params = []
        if state:
            sql += " AND state = ?"
            params.append(state)
        if district:
            sql += " AND district = ?"
            params.append(district)
        sql += " ORDER BY state, marketName"
        rows = conn.execute(sql, params).fetchall()
        return {"markets": [dict(r) for r in rows]}
    finally:
        conn.close()


@router.get("/api/market/prices")
def get_latest_market_prices(
    vegetable: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
    district: Optional[str] = Query(None),
    market: Optional[str] = Query(None),
    startDate: Optional[str] = Query(None),
    endDate: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=500),
):
    conn = get_connection()
    try:
        sql = "SELECT * FROM market_prices WHERE 1=1"
        params = []
        if vegetable:
            sql += " AND cropName = ?"
            params.append(vegetable)
        if state:
            sql += " AND state = ?"
            params.append(state)
        if district:
            sql += " AND district LIKE ?"
            params.append(f"%{district}%")
        if market:
            sql += " AND (marketName LIKE ? OR marketId = ?)"
            params.extend([f"%{market}%", market])
        if startDate:
            sql += " AND priceDate >= ?"
            params.append(startDate)
        if endDate:
            sql += " AND priceDate <= ?"
            params.append(endDate)
        sql += " ORDER BY priceDate DESC, id DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(sql, params).fetchall()
        return {"prices": [dict(r) for r in rows], "count": len(rows)}
    finally:
        conn.close()


@router.get("/api/market/history")
def get_market_history(
    vegetable: str = Query(...),
    state: Optional[str] = Query("Karnataka"),
    marketId: Optional[str] = Query(None),
    limit: int = Query(180, ge=1, le=1000),
):
    conn = get_connection()
    try:
        sql = "SELECT priceDate, ROUND(AVG(minPrice),2) as minPrice, ROUND(AVG(maxPrice),2) as maxPrice, ROUND(AVG(modalPrice),2) as modalPrice, ROUND(SUM(COALESCE(arrivalQuantity,0)),2) as arrivalQuantity, MAX(source) as source FROM market_prices WHERE cropName = ?"
        params: list = [vegetable]
        if marketId:
            sql += " AND marketId = ?"
            params.append(marketId)
        elif state:
            sql += " AND state = ?"
            params.append(state)
        sql += " GROUP BY priceDate ORDER BY priceDate DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(sql, params).fetchall()
        return {"vegetable": vegetable, "state": state, "history": [dict(r) for r in reversed(rows)]}
    finally:
        conn.close()


@router.get("/api/market/analytics")
def get_market_analytics(vegetable: str = Query("Tomato"), state: Optional[str] = Query("Karnataka")):
    return run_market_eda(vegetable, state=state, save_charts=False)


@router.get("/api/market/data-status")
def get_market_data_status():
    conn = get_connection()
    try:
        total_records = conn.execute("SELECT COUNT(*) FROM market_prices").fetchone()[0]
        latest_date = conn.execute("SELECT MAX(priceDate) FROM market_prices").fetchone()[0]
        etl_logs = conn.execute("SELECT * FROM market_etl_logs ORDER BY id DESC LIMIT 10").fetchall()
        live_api = fetch_data_gov_in_agmarknet() if False else None  # status check without blocking
        import os
        return {
            "totalRecords": total_records,
            "latestPriceDate": latest_date,
            "dataGovInApiConfigured": bool((os.getenv("DATA_GOV_IN_API_KEY", "") or "").strip()),
            "recentEtlLogs": [dict(l) for l in etl_logs],
        }
    finally:
        conn.close()


@router.post("/api/market/import-csv")
async def import_market_csv(
    file: UploadFile = File(...),
    sourceName: str = Form("Manual CSV Import"),
    defaultCrop: Optional[str] = Form(None),
    current_user: dict = Depends(require_role("admin", "farmer")),
):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Please upload a valid .csv file")
    contents = await file.read()
    try:
        df = pd.read_csv(io.BytesIO(contents))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse CSV: {exc}")
    return run_etl_dataframe(df, source_name=sourceName, source_url=f"upload://{file.filename}", default_crop=defaultCrop)


@router.post("/api/market/compare")
def compare_markets(body: CompareRequest):
    from services.maps import compute_route, estimate_delivery_cost
    conn = get_connection()
    try:
        results = []
        for mid in body.marketIds:
            row = conn.execute(
                """
                SELECT mp.*, am.latitude, am.longitude
                  FROM market_prices mp
                  LEFT JOIN agricultural_markets am ON am.marketId = mp.marketId
                 WHERE mp.cropName = ? AND mp.marketId = ?
                 ORDER BY mp.priceDate DESC LIMIT 1
                """,
                (body.vegetable, mid),
            ).fetchone()
            if not row:
                continue
            r = dict(row)
            t_cost = 0.0
            dist_km = None
            if r.get("latitude") is not None and body.farmerLat is not None:
                rt = compute_route(body.farmerLat, body.farmerLng, r["latitude"], r["longitude"], alternatives=False)
                dist_km = rt["distanceKm"]
                t_cost = estimate_delivery_cost(dist_km)["totalDeliveryCharge"]
            gross = round(float(r["modalPrice"]) * body.quantityKg, 2)
            results.append({
                "marketId": r["marketId"],
                "marketName": r["marketName"],
                "modalPrice": r["modalPrice"],
                "priceDate": r["priceDate"],
                "distanceKm": dist_km,
                "estimatedTransportCost": t_cost,
                "grossRevenue": gross,
                "estimatedNetRevenue": round(gross - t_cost, 2),
            })
        return {"vegetable": body.vegetable, "comparisons": results}
    finally:
        conn.close()


@router.post("/api/market/recommend")
def recommend_market(body: RecommendRequest):
    return recommend_best_markets(
        vegetable=body.vegetable,
        farmer_lat=body.farmerLat,
        farmer_lng=body.farmerLng,
        quantity_kg=body.quantityKg,
        quality_grade=body.qualityGrade,
        state=body.state,
        transport_type=body.transportType,
        packaging_cost=body.packagingCost,
        other_selling_costs=body.otherSellingCosts,
    )


@router.post("/api/farmer/profit-calculator")
def farmer_profit_calculator(body: ProfitCalcRequest):
    if body.harvestQuantityKg <= 0 or body.currentMarketPrice < 0:
        raise HTTPException(status_code=422, detail="Quantity must be > 0 and prices non-negative")
    return calculate_farmer_profit(
        vegetable=body.vegetable,
        quantity_kg=body.harvestQuantityKg,
        quality_grade=body.qualityGrade,
        current_market_price=body.currentMarketPrice,
        expected_selling_price=body.expectedSellingPrice,
        transportation_cost=body.transportationCost,
        packaging_cost=body.packagingCost,
        other_expenses=body.otherExpenses,
    )


@router.get("/api/market/assistant-summary")
def assistant_market_summary(
    vegetable: str = Query("Tomato"),
    farmerLat: float = Query(13.1367),
    farmerLng: float = Query(78.1291),
    quantityKg: float = Query(500.0),
    state: str = Query("Karnataka"),
):
    return build_ai_assistant_summary(vegetable, farmerLat, farmerLng, quantityKg, state)


@router.get("/api/forecast/{vegetable}")
def forecast_vegetable(vegetable: str, state: Optional[str] = Query("Karnataka")):
    return train_and_forecast_7_days(vegetable, state=state, save_chart=False, persist_db=True)


@router.get("/api/forecast/{vegetable}/{market_id}")
def forecast_vegetable_market(vegetable: str, market_id: str):
    return train_and_forecast_7_days(vegetable, market_id=market_id, state=None, save_chart=False, persist_db=True)
