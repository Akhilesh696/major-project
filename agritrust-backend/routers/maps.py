"""
Maps & Route Calculation Router — /api/maps
- GET  /api/maps/status   : Google Maps API configuration status (no key exposed)
- POST /api/maps/distance : Distance & delivery cost estimation
- POST /api/maps/route    : Route calculation (with alternatives) + cost estimation
- GET  /api/maps/markets  : Nearby agricultural markets (Places API)
"""
from fastapi import APIRouter, Query
from pydantic import BaseModel

from services.maps import (
    get_maps_api_key,
    compute_route,
    estimate_delivery_cost,
    find_nearby_markets,
)

router = APIRouter(prefix="/api/maps", tags=["maps"])


class RouteRequest(BaseModel):
    originLat: float
    originLng: float
    destLat: float
    destLng: float
    transportType: str = "mini_truck"
    alternatives: bool = True


@router.get("/status")
def maps_status():
    key = get_maps_api_key()
    return {
        "configured": bool(key),
        "mode": "google_maps_api" if key else "haversine_estimate_fallback",
    }


@router.post("/distance")
def calculate_distance(body: RouteRequest):
    route = compute_route(body.originLat, body.originLng, body.destLat, body.destLng, alternatives=False)
    cost = estimate_delivery_cost(route["distanceKm"], body.transportType, route["durationMinutes"])
    return {
        "mode": route["mode"],
        "apiConfigured": route["apiConfigured"],
        "distanceKm": route["distanceKm"],
        "durationMinutes": route["durationMinutes"],
        "durationText": route["durationText"],
        "estimatedArrival": route["estimatedArrival"],
        "cost": cost,
    }


@router.post("/route")
def calculate_route(body: RouteRequest):
    route = compute_route(body.originLat, body.originLng, body.destLat, body.destLng, alternatives=body.alternatives)
    cost = estimate_delivery_cost(route["distanceKm"], body.transportType, route["durationMinutes"])
    return {**route, "cost": cost}


@router.get("/markets")
def get_nearby_markets(lat: float = Query(...), lng: float = Query(...), radius: int = Query(10000)):
    return find_nearby_markets(lat, lng, radius_m=radius)
