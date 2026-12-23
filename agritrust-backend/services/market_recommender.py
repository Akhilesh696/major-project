"""
Phase 8 Step 7, 8, 12: Best Market Recommendation, Farmer Profit Calculator & AI Market Assistant Data.
- Combines Google Maps / Haversine route distance & transport cost with latest modal prices
- Computes Expected Net Revenue = Expected Selling Revenue - Transportation Cost - Selling Costs
- Warns when market price data is stale (> 7 days old)
- Clearly distinguishes estimated revenue from guaranteed income
"""
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List

from database import get_connection
from services.maps import compute_route, estimate_delivery_cost
from services.price_forecast import train_and_forecast_7_days

GRADE_PRICE_MULTIPLIERS = {"A": 1.15, "B": 1.0, "C": 0.70}


def calculate_farmer_profit(
    vegetable: str,
    quantity_kg: float,
    quality_grade: str,
    current_market_price: float,
    expected_selling_price: Optional[float] = None,
    transportation_cost: float = 0.0,
    packaging_cost: float = 0.0,
    other_expenses: float = 0.0,
) -> Dict[str, Any]:
    mult = GRADE_PRICE_MULTIPLIERS.get((quality_grade or "B").upper(), 1.0)
    unit_price = expected_selling_price if expected_selling_price is not None else round(current_market_price * mult, 2)
    gross_revenue = round(float(quantity_kg) * float(unit_price), 2)
    total_costs = round(float(transportation_cost) + float(packaging_cost) + float(other_expenses), 2)
    net_revenue = round(gross_revenue - total_costs, 2)
    profit_per_kg = round(net_revenue / float(quantity_kg), 2) if quantity_kg > 0 else 0.0

    return {
        "vegetable": vegetable,
        "harvestQuantityKg": float(quantity_kg),
        "qualityGrade": quality_grade,
        "currentMarketPricePerKg": round(float(current_market_price), 2),
        "expectedSellingPricePerKg": round(float(unit_price), 2),
        "grossRevenue": gross_revenue,
        "transportationCost": round(float(transportation_cost), 2),
        "packagingCost": round(float(packaging_cost), 2),
        "otherExpenses": round(float(other_expenses), 2),
        "estimatedNetRevenue": net_revenue,
        "estimatedProfit": net_revenue,
        "estimatedProfitPerKg": profit_per_kg,
        "currency": "INR",
        "disclaimer": "Estimated revenue and profit based on entered/historical prices; not guaranteed income.",
    }


def recommend_best_markets(
    vegetable: str,
    farmer_lat: float,
    farmer_lng: float,
    quantity_kg: float,
    quality_grade: str = "A",
    state: Optional[str] = "Karnataka",
    transport_type: str = "mini_truck",
    packaging_cost: float = 0.0,
    other_selling_costs: float = 0.0,
    limit: int = 8,
) -> Dict[str, Any]:
    conn = get_connection()
    try:
        sql = """
            SELECT mp.marketId, mp.marketName, mp.district, mp.state,
                   mp.modalPrice, mp.minPrice, mp.maxPrice, mp.priceDate, mp.source,
                   am.latitude, am.longitude
              FROM market_prices mp
              JOIN agricultural_markets am ON am.marketId = mp.marketId
              JOIN (
                    SELECT marketId, MAX(priceDate) AS maxDate
                      FROM market_prices
                     WHERE cropName = ?
                     GROUP BY marketId
              ) latest ON latest.marketId = mp.marketId AND latest.maxDate = mp.priceDate
             WHERE mp.cropName = ?
        """
        params: list = [vegetable, vegetable]
        if state:
            sql += " AND mp.state = ?"
            params.append(state)
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    if not rows:
        return {
            "status": "insufficient_data",
            "vegetable": vegetable,
            "state": state,
            "recommendations": [],
            "message": f"No market price records found for {vegetable} in {state or 'all states'}.",
        }

    mult = GRADE_PRICE_MULTIPLIERS.get((quality_grade or "B").upper(), 1.0)
    today = datetime.now(timezone.utc).date()
    candidates: List[Dict[str, Any]] = []

    for r in rows:
        r = dict(r)
        lat, lng = r.get("latitude"), r.get("longitude")
        if lat is None or lng is None:
            continue

        route = compute_route(farmer_lat, farmer_lng, lat, lng, alternatives=False)
        cost = estimate_delivery_cost(route["distanceKm"], transport_type, route["durationMinutes"])
        transport_cost = cost["totalDeliveryCharge"]

        modal_price = float(r["modalPrice"])
        expected_sell_price = round(modal_price * mult, 2)
        gross_rev = round(expected_sell_price * float(quantity_kg), 2)
        net_rev = round(gross_rev - transport_cost - float(packaging_cost) - float(other_selling_costs), 2)

        p_date = datetime.strptime(r["priceDate"], "%Y-%m-%d").date()
        age_days = (today - p_date).days
        is_stale = age_days > 7

        candidates.append({
            "marketId": r["marketId"],
            "marketName": r["marketName"],
            "district": r["district"],
            "state": r["state"],
            "latitude": lat,
            "longitude": lng,
            "modalPricePerKg": modal_price,
            "expectedSellingPricePerKg": expected_sell_price,
            "priceDate": r["priceDate"],
            "dataAgeDays": age_days,
            "staleDataWarning": is_stale,
            "source": r["source"],
            "distanceKm": route["distanceKm"],
            "durationText": route["durationText"],
            "routeMode": route["mode"],
            "estimatedTransportationCost": transport_cost,
            "grossRevenue": gross_rev,
            "estimatedNetRevenue": net_rev,
            "estimatedProfitPerKg": round(net_rev / float(quantity_kg), 2) if quantity_kg > 0 else 0.0,
        })

    if not candidates:
        return {
            "status": "no_geocoded_markets",
            "vegetable": vegetable,
            "recommendations": [],
            "message": "Market records found, but none have coordinates for distance calculation.",
        }

    candidates.sort(key=lambda x: x["estimatedNetRevenue"], reverse=True)
    top = candidates[:limit]
    best = top[0]
    stale_note = " Warning: latest price record is historical (>7 days old)." if best["staleDataWarning"] else ""
    explanation = (
        f"Recommended {best['marketName']} ({best['district']}, {best['state']}): "
        f"Modal price ₹{best['modalPricePerKg']}/kg, {best['distanceKm']} km away "
        f"(est. transport ₹{best['estimatedTransportationCost']}), yielding highest estimated net revenue "
        f"₹{best['estimatedNetRevenue']}.{stale_note}"
    )

    return {
        "status": "ok",
        "vegetable": vegetable,
        "quantityKg": quantity_kg,
        "qualityGrade": quality_grade,
        "recommendedMarket": best,
        "explanation": explanation,
        "recommendations": top,
        "disclaimer": "Estimated net revenue is not guaranteed income.",
    }


def build_ai_assistant_summary(
    vegetable: str,
    farmer_lat: float = 13.1367,
    farmer_lng: float = 78.1291,
    quantity_kg: float = 500.0,
    state: str = "Karnataka",
) -> Dict[str, Any]:
    """Structured real-data summary for the future multilingual AI market assistant."""
    rec = recommend_best_markets(vegetable, farmer_lat, farmer_lng, quantity_kg, state=state, limit=5)
    fc = train_and_forecast_7_days(vegetable, state=state, save_chart=False, persist_db=False)
    highest_modal = max(rec.get("recommendations", []), key=lambda x: x["modalPricePerKg"], default=None)

    return {
        "vegetable": vegetable,
        "state": state,
        "highestModalPriceMarket": highest_modal,
        "bestNetRevenueMarket": rec.get("recommendedMarket"),
        "recommendationReason": rec.get("explanation"),
        "sevenDayForecast": fc.get("forecast") if fc.get("status") == "ok" else None,
        "forecastStatus": fc.get("status"),
        "latestPrice": fc.get("latestAvailablePrice"),
        "latestPriceDate": fc.get("latestPriceDate"),
        "dataSource": fc.get("source"),
    }
