"""
Locations Router — /api/locations
- POST /api/locations/farmer    : Register/update farmer farm address + lat/lng
- POST /api/locations/buyer     : Register/add buyer delivery address + lat/lng
- GET  /api/locations/{user_id} : Retrieve saved locations (owner, admin, or assigned transporter)
"""
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel

from database import get_connection
from routers.auth import get_current_user, require_role
from services.maps import geocode_address

router = APIRouter(prefix="/api/locations", tags=["locations"])


class LocationInput(BaseModel):
    address: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    label: str = "Primary"
    isDefault: bool = True
    confirmed: bool = True


def _save_location(user_id: int, role_type: str, body: LocationInput) -> dict:
    if not body.address or not body.address.strip():
        raise HTTPException(status_code=422, detail="Address is required")

    lat, lng = body.latitude, body.longitude
    formatted_addr = body.address.strip()

    if lat is None or lng is None:
        geo = geocode_address(formatted_addr)
        if geo:
            lat, lng = geo["latitude"], geo["longitude"]
            formatted_addr = geo["formattedAddress"]
        else:
            raise HTTPException(
                status_code=422,
                detail="Latitude and longitude are required when Google Geocoding API is not configured.",
            )

    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise HTTPException(status_code=422, detail="Invalid latitude or longitude range")

    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    try:
        if body.isDefault:
            conn.execute(
                "UPDATE user_locations SET isDefault = 0 WHERE userId = ? AND roleType = ?",
                (user_id, role_type),
            )
        cur = conn.execute(
            """
            INSERT INTO user_locations
              (userId, roleType, label, address, latitude, longitude, isDefault, confirmed, createdAt, updatedAt)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, role_type, body.label, formatted_addr, lat, lng, 1 if body.isDefault else 0, 1 if body.confirmed else 0, now, now),
        )
        conn.execute("UPDATE users SET location = ?, updatedAt = ? WHERE id = ?", (formatted_addr, now, user_id))
        conn.commit()
        row = conn.execute("SELECT * FROM user_locations WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)
    finally:
        conn.close()


@router.post("/farmer", status_code=201)
def save_farmer_location(
    body: LocationInput,
    current_user: dict = Depends(require_role("farmer", "admin")),
):
    return _save_location(current_user["id"], "farmer", body)


@router.post("/buyer", status_code=201)
def save_buyer_location(
    body: LocationInput,
    current_user: dict = Depends(require_role("buyer", "admin")),
):
    return _save_location(current_user["id"], "buyer", body)


@router.get("/{user_id}")
def get_user_locations(user_id: int, current_user: dict = Depends(get_current_user)):
    role = current_user.get("role")
    if role not in ("admin", "transporter") and current_user.get("id") != user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM user_locations WHERE userId = ? ORDER BY isDefault DESC, id DESC",
            (user_id,),
        ).fetchall()
        return {"userId": user_id, "locations": [dict(r) for r in rows]}
    finally:
        conn.close()
