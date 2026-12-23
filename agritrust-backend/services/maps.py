"""
Google Maps Service for AgriTrust ML.
- Routes API v2 (computeRoutes with alternative routes)
- Geocoding API & Places Nearby Search (agricultural markets)
- Graceful fallback (clearly labeled haversine_estimate_fallback) when GOOGLE_MAPS_API_KEY is unset
- Admin-configurable delivery cost estimation
"""
import os
import math
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any

import requests
from database import get_connection

logger = logging.getLogger(__name__)

ROUTES_API_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
GEOCODE_API_URL = "https://maps.googleapis.com/maps/api/geocode/json"
PLACES_API_URL = "https://maps.googleapis.com/maps/api/place/nearbysearch/json"


def get_maps_api_key() -> str:
    return (os.getenv("GOOGLE_MAPS_API_KEY", "") or "").strip()


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def format_duration(minutes: float) -> str:
    mins = max(1, int(round(minutes)))
    h, m = divmod(mins, 60)
    return f"{h}h {m}m" if h > 0 else f"{m}m"


def compute_route(
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
    alternatives: bool = True,
) -> Dict[str, Any]:
    """
    Calculate delivery distance, duration, ETA, and polyline using Google Maps Routes API.
    Falls back cleanly to straight-line Haversine estimate if GOOGLE_MAPS_API_KEY is unset or API fails.
    """
    api_key = get_maps_api_key()
    if api_key:
        try:
            headers = {
                "Content-Type": "application/json",
                "X-Goog-Api-Key": api_key,
                "X-Goog-FieldMask": "routes.duration,routes.distanceMeters,routes.polyline.encodedPolyline,routes.description",
            }
            payload = {
                "origin": {"location": {"latLng": {"latitude": origin_lat, "longitude": origin_lng}}},
                "destination": {"location": {"latLng": {"latitude": dest_lat, "longitude": dest_lng}}},
                "travelMode": "DRIVE",
                "routingPreference": "TRAFFIC_AWARE",
                "computeAlternativeRoutes": alternatives,
            }
            resp = requests.post(ROUTES_API_URL, json=payload, headers=headers, timeout=10)
            if resp.status_code == 200:
                routes = resp.json().get("routes", [])
                if routes:
                    parsed = []
                    for r in routes:
                        dist_km = round(r.get("distanceMeters", 0) / 1000.0, 2)
                        dur_sec = int(str(r.get("duration", "0s")).rstrip("s") or 0)
                        dur_min = round(dur_sec / 60.0, 1)
                        eta = (datetime.now(timezone.utc) + timedelta(minutes=dur_min)).isoformat()
                        parsed.append({
                            "distanceKm": dist_km,
                            "durationMinutes": dur_min,
                            "durationText": format_duration(dur_min),
                            "estimatedArrival": eta,
                            "encodedPolyline": r.get("polyline", {}).get("encodedPolyline"),
                            "description": r.get("description") or "Recommended route",
                        })
                    primary = parsed[0]
                    return {
                        "mode": "google_routes_api",
                        "apiConfigured": True,
                        **primary,
                        "alternativeRoutes": parsed[1:],
                    }
            logger.warning("Google Routes API returned %s: %s", resp.status_code, resp.text[:200])
        except Exception as exc:
            logger.warning("Google Routes API call failed: %s", exc)

    # Graceful fallback when GOOGLE_MAPS_API_KEY is unset or unavailable
    dist_km = haversine_km(origin_lat, origin_lng, dest_lat, dest_lng)
    est_road_km = round(dist_km * 1.25, 2)
    est_min = round((est_road_km / 40.0) * 60.0, 1)  # ~40 km/h average rural-highway speed
    eta = (datetime.now(timezone.utc) + timedelta(minutes=est_min)).isoformat()
    return {
        "mode": "haversine_estimate_fallback",
        "apiConfigured": bool(api_key),
        "distanceKm": est_road_km,
        "durationMinutes": est_min,
        "durationText": format_duration(est_min),
        "estimatedArrival": eta,
        "encodedPolyline": None,
        "description": "Estimated straight-line x1.25 fallback (configure GOOGLE_MAPS_API_KEY for live Google Routes)",
        "alternativeRoutes": [],
    }


def geocode_address(address: str) -> Optional[Dict[str, Any]]:
    api_key = get_maps_api_key()
    if not api_key:
        return None
    try:
        resp = requests.get(GEOCODE_API_URL, params={"address": address, "key": api_key}, timeout=10)
        if resp.status_code == 200:
            results = resp.json().get("results", [])
            if results:
                loc = results[0]["geometry"]["location"]
                return {
                    "formattedAddress": results[0].get("formatted_address", address),
                    "latitude": loc["lat"],
                    "longitude": loc["lng"],
                }
    except Exception as exc:
        logger.warning("Geocoding failed: %s", exc)
    return None


def find_nearby_markets(lat: float, lng: float, radius_m: int = 10000) -> Dict[str, Any]:
    api_key = get_maps_api_key()
    if not api_key:
        return {"configured": False, "markets": [], "note": "GOOGLE_MAPS_API_KEY not configured"}
    try:
        resp = requests.get(
            PLACES_API_URL,
            params={"location": f"{lat},{lng}", "radius": radius_m, "keyword": "agricultural market mandi", "key": api_key},
            timeout=10,
        )
        if resp.status_code == 200:
            places = resp.json().get("results", [])[:8]
            return {
                "configured": True,
                "markets": [
                    {
                        "name": p.get("name"),
                        "address": p.get("vicinity"),
                        "latitude": p.get("geometry", {}).get("location", {}).get("lat"),
                        "longitude": p.get("geometry", {}).get("location", {}).get("lng"),
                    }
                    for p in places
                ],
            }
    except Exception as exc:
        logger.warning("Places API failed: %s", exc)
    return {"configured": True, "markets": []}


def estimate_delivery_cost(distance_km: float, transport_type: str = "mini_truck", duration_min: Optional[float] = None) -> Dict[str, Any]:
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT baseFee, ratePerKm FROM delivery_pricing_config WHERE transportType = ?",
            (transport_type,),
        ).fetchone()
    finally:
        conn.close()

    base_fee = float(row["baseFee"]) if row else 50.0
    rate_per_km = float(row["ratePerKm"]) if row else 12.0
    distance_cost = round(float(distance_km) * rate_per_km, 2)
    total_charge = round(base_fee + distance_cost, 2)
    return {
        "transportType": transport_type,
        "distanceKm": round(float(distance_km), 2),
        "estimatedDurationMin": duration_min,
        "baseFee": base_fee,
        "ratePerKm": rate_per_km,
        "estimatedTransportationCost": distance_cost,
        "totalDeliveryCharge": total_charge,
        "currency": "INR",
    }
