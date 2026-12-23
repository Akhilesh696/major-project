"""
Delivery & Logistics Router — /api/delivery
- Transporter registration, availability, and admin assignment
- 7-stage delivery status management + notifications + non-blocking blockchain milestone sync
- GPS-based live location updates (requires explicit permission; stops on completion)
- Admin-configurable delivery pricing
"""
import logging
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel

from database import get_connection
from routers.auth import get_current_user, require_role
from services.maps import compute_route, estimate_delivery_cost

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/delivery", tags=["delivery"])

VALID_DELIVERY_STATUSES = [
    "Order Confirmed",
    "Awaiting Pickup",
    "Picked Up",
    "In Transit",
    "Reached Destination",
    "Delivered",
    "Delivery Failed",
]
TERMINAL_STATUSES = {"Delivered", "Delivery Failed"}

STATUS_TO_CHAIN = {
    "Picked Up": "InTransit",
    "In Transit": "InTransit",
    "Delivered": "Delivered",
}


class TransporterRegisterRequest(BaseModel):
    vehicleType: str = "mini_truck"
    vehicleNumber: Optional[str] = None
    availability: str = "available"


class AvailabilityRequest(BaseModel):
    availability: str


class AssignDeliveryRequest(BaseModel):
    orderId: str
    transporterId: int
    transportType: str = "mini_truck"
    pickupLat: Optional[float] = None
    pickupLng: Optional[float] = None
    pickupAddress: Optional[str] = None
    dropLat: Optional[float] = None
    dropLng: Optional[float] = None
    dropAddress: Optional[str] = None


class DeliveryStatusRequest(BaseModel):
    status: str
    notes: Optional[str] = None


class GpsLocationRequest(BaseModel):
    latitude: float
    longitude: float
    accuracyMeters: Optional[float] = None
    permissionGranted: bool = False


class PricingUpdateRequest(BaseModel):
    transportType: str
    baseFee: float
    ratePerKm: float


def _create_notification(conn, user_id: Optional[int], order_id: str, n_type: str, title: str, message: str):
    if not user_id:
        return
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "INSERT INTO notifications (userId, orderId, type, title, message, createdAt) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, order_id, n_type, title, message, now),
    )


def _sync_delivery_to_chain(batch_id: str, delivery_status: str) -> str:
    chain_status = STATUS_TO_CHAIN.get(delivery_status)
    if not chain_status:
        return "Skipped"
    try:
        from services.blockchain import update_batch_status_on_chain
        from routers.blockchain import record_confirmed_tx
        res = update_batch_status_on_chain(batch_id, chain_status)
        if res.get("success") and res.get("txHash"):
            record_confirmed_tx(
                batch_id=batch_id,
                tx_hash=res["txHash"],
                contract_address=res.get("contractAddress") or "",
                network_id=res.get("chainId"),
                block_number=res.get("blockNumber"),
                action=f"delivery:{delivery_status}",
            )
            return "Confirmed"
    except Exception as exc:
        logger.warning("Non-blocking blockchain milestone sync deferred for %s: %s", batch_id, exc)
    return "RetryNeeded"


@router.post("/transporter/register", status_code=201)
def register_transporter(
    body: TransporterRegisterRequest,
    current_user: dict = Depends(require_role("transporter", "admin")),
):
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO transporters (userId, vehicleType, vehicleNumber, availability, createdAt, updatedAt)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(userId) DO UPDATE SET
              vehicleType = excluded.vehicleType,
              vehicleNumber = excluded.vehicleNumber,
              availability = excluded.availability,
              updatedAt = excluded.updatedAt
            """,
            (current_user["id"], body.vehicleType, body.vehicleNumber or "", body.availability, now, now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM transporters WHERE userId = ?", (current_user["id"],)).fetchone()
        return dict(row)
    finally:
        conn.close()


@router.put("/transporter/availability")
def update_availability(
    body: AvailabilityRequest,
    current_user: dict = Depends(require_role("transporter", "admin")),
):
    if body.availability not in ("available", "busy", "offline"):
        raise HTTPException(status_code=422, detail="availability must be available, busy, or offline")
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE transporters SET availability = ?, updatedAt = ? WHERE userId = ?",
            (body.availability, now, current_user["id"]),
        )
        conn.commit()
        return {"userId": current_user["id"], "availability": body.availability}
    finally:
        conn.close()


@router.get("/transporters")
def list_transporters(current_user: dict = Depends(require_role("admin", "transporter"))):
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT u.id as userId, u.name, u.email, u.location,
                   COALESCE(t.vehicleType, 'mini_truck') as vehicleType,
                   t.vehicleNumber,
                   COALESCE(t.availability, 'available') as availability
              FROM users u
              LEFT JOIN transporters t ON t.userId = u.id
             WHERE u.role = 'transporter' AND u.status = 'active'
            """
        ).fetchall()
        return {"transporters": [dict(r) for r in rows]}
    finally:
        conn.close()


@router.put("/pricing")
def update_delivery_pricing(
    body: PricingUpdateRequest,
    current_user: dict = Depends(require_role("admin")),
):
    if body.baseFee < 0 or body.ratePerKm < 0:
        raise HTTPException(status_code=422, detail="Rates must be non-negative")
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO delivery_pricing_config (transportType, baseFee, ratePerKm, updatedBy, updatedAt)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(transportType) DO UPDATE SET
              baseFee = excluded.baseFee,
              ratePerKm = excluded.ratePerKm,
              updatedBy = excluded.updatedBy,
              updatedAt = excluded.updatedAt
            """,
            (body.transportType, body.baseFee, body.ratePerKm, current_user["email"], now),
        )
        conn.commit()
        return {"transportType": body.transportType, "baseFee": body.baseFee, "ratePerKm": body.ratePerKm}
    finally:
        conn.close()


@router.get("/notifications/me")
def get_my_notifications(current_user: dict = Depends(get_current_user)):
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM notifications WHERE userId = ? ORDER BY id DESC LIMIT 30",
            (current_user["id"],),
        ).fetchall()
        return {"notifications": [dict(r) for r in rows]}
    finally:
        conn.close()


@router.post("/assign", status_code=201)
def assign_delivery(
    body: AssignDeliveryRequest,
    current_user: dict = Depends(require_role("admin")),
):
    conn = get_connection()
    try:
        ord_row = conn.execute("SELECT * FROM orders WHERE orderId = ?", (body.orderId,)).fetchone()
        if not ord_row:
            raise HTTPException(status_code=404, detail=f"Order '{body.orderId}' not found")
        order = dict(ord_row)

        batch_row = conn.execute("SELECT * FROM batches WHERE batchId = ?", (order["batchId"],)).fetchone()
        batch = dict(batch_row) if batch_row else {}
        farmer_id = batch.get("userId")
        buyer_id = order.get("buyerId")

        t_user = conn.execute(
            "SELECT id, name FROM users WHERE id = ? AND role = 'transporter'",
            (body.transporterId,),
        ).fetchone()
        if not t_user:
            raise HTTPException(status_code=404, detail=f"Transporter {body.transporterId} not found")

        # Resolve pickup (farmer) & drop (buyer) coordinates
        f_loc = conn.execute(
            "SELECT address, latitude, longitude FROM user_locations WHERE userId = ? AND roleType = 'farmer' ORDER BY isDefault DESC, id DESC LIMIT 1",
            (farmer_id,),
        ).fetchone() if farmer_id else None
        b_loc = conn.execute(
            "SELECT address, latitude, longitude FROM user_locations WHERE userId = ? AND roleType = 'buyer' ORDER BY isDefault DESC, id DESC LIMIT 1",
            (buyer_id,),
        ).fetchone() if buyer_id else None

        p_lat = body.pickupLat if body.pickupLat is not None else (f_loc["latitude"] if f_loc else None)
        p_lng = body.pickupLng if body.pickupLng is not None else (f_loc["longitude"] if f_loc else None)
        p_addr = body.pickupAddress or (f_loc["address"] if f_loc else batch.get("location") or "Farm")

        d_lat = body.dropLat if body.dropLat is not None else (b_loc["latitude"] if b_loc else None)
        d_lng = body.dropLng if body.dropLng is not None else (b_loc["longitude"] if b_loc else None)
        d_addr = body.dropAddress or (b_loc["address"] if b_loc else "Buyer Destination")

        dist_km, dur_min, dur_text, est_cost, rate_km = None, None, None, None, None
        if None not in (p_lat, p_lng, d_lat, d_lng):
            route = compute_route(p_lat, p_lng, d_lat, d_lng, alternatives=False)
            cost = estimate_delivery_cost(route["distanceKm"], body.transportType, route["durationMinutes"])
            dist_km = route["distanceKm"]
            dur_min = route["durationMinutes"]
            dur_text = route["durationText"]
            est_cost = cost["totalDeliveryCharge"]
            rate_km = cost["ratePerKm"]

        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            INSERT INTO deliveries
              (orderId, batchId, farmerId, buyerId, transporterId,
               pickupAddress, pickupLat, pickupLng, dropAddress, dropLat, dropLng,
               routeDistanceKm, estimatedDurationMin, estimatedDurationText,
               estimatedCost, costPerKm, transportType, deliveryStatus, assignedAt, createdAt, updatedAt)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Awaiting Pickup', ?, ?, ?)
            ON CONFLICT(orderId) DO UPDATE SET
              transporterId = excluded.transporterId,
              pickupAddress = excluded.pickupAddress,
              pickupLat = excluded.pickupLat,
              pickupLng = excluded.pickupLng,
              dropAddress = excluded.dropAddress,
              dropLat = excluded.dropLat,
              dropLng = excluded.dropLng,
              routeDistanceKm = excluded.routeDistanceKm,
              estimatedDurationMin = excluded.estimatedDurationMin,
              estimatedDurationText = excluded.estimatedDurationText,
              estimatedCost = excluded.estimatedCost,
              costPerKm = excluded.costPerKm,
              transportType = excluded.transportType,
              deliveryStatus = 'Awaiting Pickup',
              assignedAt = excluded.assignedAt,
              updatedAt = excluded.updatedAt
            """,
            (
                body.orderId, order["batchId"], farmer_id, buyer_id, body.transporterId,
                p_addr, p_lat, p_lng, d_addr, d_lat, d_lng,
                dist_km, dur_min, dur_text, est_cost, rate_km, body.transportType, now, now, now,
            ),
        )
        conn.execute(
            "INSERT INTO delivery_status_logs (orderId, batchId, status, updatedBy, updatedByRole, notes, timestamp) VALUES (?, ?, 'Awaiting Pickup', ?, ?, ?, ?)",
            (body.orderId, order["batchId"], current_user["id"], current_user["role"], f"Assigned to transporter {t_user['name']}", now),
        )
        _create_notification(conn, farmer_id, body.orderId, "transporter_assigned", "Transporter Assigned", f"Transporter {t_user['name']} assigned for order {body.orderId}.")
        _create_notification(conn, buyer_id, body.orderId, "transporter_assigned", "Transporter Assigned", f"Your order {body.orderId} is awaiting pickup by {t_user['name']}.")
        _create_notification(conn, body.transporterId, body.orderId, "delivery_assigned", "New Delivery Assigned", f"Pickup at {p_addr} -> {d_addr} for order {body.orderId}.")
        conn.commit()

        row = conn.execute("SELECT * FROM deliveries WHERE orderId = ?", (body.orderId,)).fetchone()
        return dict(row)
    finally:
        conn.close()


@router.get("")
def list_deliveries(current_user: dict = Depends(get_current_user)):
    role = current_user.get("role")
    uid = current_user.get("id")
    conn = get_connection()
    try:
        if role == "admin":
            rows = conn.execute("SELECT * FROM deliveries ORDER BY id DESC").fetchall()
        elif role == "transporter":
            rows = conn.execute("SELECT * FROM deliveries WHERE transporterId = ? ORDER BY id DESC", (uid,)).fetchall()
        elif role == "farmer":
            rows = conn.execute("SELECT * FROM deliveries WHERE farmerId = ? ORDER BY id DESC", (uid,)).fetchall()
        elif role == "buyer":
            rows = conn.execute("SELECT * FROM deliveries WHERE buyerId = ? ORDER BY id DESC", (uid,)).fetchall()
        else:
            raise HTTPException(status_code=403, detail="Access denied")
        return {"deliveries": [dict(r) for r in rows]}
    finally:
        conn.close()


def _authorize_delivery_access(delivery: dict, user: dict):
    role = user.get("role")
    uid = user.get("id")
    if role == "admin":
        return
    if uid in (delivery.get("farmerId"), delivery.get("buyerId"), delivery.get("transporterId")):
        return
    raise HTTPException(status_code=403, detail="Access denied to this delivery")


@router.get("/{order_id}")
def get_delivery(order_id: str, current_user: dict = Depends(get_current_user)):
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM deliveries WHERE orderId = ?", (order_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Delivery for order '{order_id}' not found")
        delivery = dict(row)
        _authorize_delivery_access(delivery, current_user)
        logs = conn.execute("SELECT * FROM delivery_status_logs WHERE orderId = ? ORDER BY id ASC", (order_id,)).fetchall()
        delivery["statusHistory"] = [dict(l) for l in logs]
        return delivery
    finally:
        conn.close()


@router.put("/{order_id}/status")
def update_delivery_status(
    order_id: str,
    body: DeliveryStatusRequest,
    current_user: dict = Depends(get_current_user),
):
    if body.status not in VALID_DELIVERY_STATUSES:
        raise HTTPException(status_code=422, detail=f"Invalid status. Allowed: {VALID_DELIVERY_STATUSES}")

    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM deliveries WHERE orderId = ?", (order_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Delivery for order '{order_id}' not found")
        delivery = dict(row)

        role = current_user.get("role")
        uid = current_user.get("id")
        if role not in ("admin",) and not (role == "transporter" and delivery.get("transporterId") == uid):
            raise HTTPException(status_code=403, detail="Only admin or assigned transporter can update delivery status")

        now = datetime.now(timezone.utc).isoformat()
        picked_up_at = now if body.status == "Picked Up" else delivery.get("pickedUpAt")
        delivered_at = now if body.status == "Delivered" else delivery.get("deliveredAt")
        sync_status = _sync_delivery_to_chain(delivery["batchId"], body.status)

        conn.execute(
            """
            UPDATE deliveries
               SET deliveryStatus = ?, pickedUpAt = ?, deliveredAt = ?,
                   blockchainSyncStatus = ?, updatedAt = ?
             WHERE orderId = ?
            """,
            (body.status, picked_up_at, delivered_at, sync_status, now, order_id),
        )
        conn.execute(
            "INSERT INTO delivery_status_logs (orderId, batchId, status, updatedBy, updatedByRole, notes, timestamp) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (order_id, delivery["batchId"], body.status, uid, role, body.notes or "", now),
        )

        # Update batch status on key milestones
        if body.status in ("Picked Up", "In Transit"):
            conn.execute("UPDATE batches SET status = 'InTransit', updatedAt = ? WHERE batchId = ?", (now, delivery["batchId"]))
        elif body.status == "Delivered":
            conn.execute("UPDATE batches SET status = 'Delivered', updatedAt = ? WHERE batchId = ?", (now, delivery["batchId"]))

        _create_notification(conn, delivery.get("buyerId"), order_id, "delivery_status", f"Delivery: {body.status}", f"Order {order_id} status updated to {body.status}.")
        _create_notification(conn, delivery.get("farmerId"), order_id, "delivery_status", f"Delivery: {body.status}", f"Batch {delivery['batchId']} (Order {order_id}) is now {body.status}.")
        conn.commit()

        updated = dict(conn.execute("SELECT * FROM deliveries WHERE orderId = ?", (order_id,)).fetchone())
        return updated
    finally:
        conn.close()


@router.post("/{order_id}/location")
def update_gps_location(
    order_id: str,
    body: GpsLocationRequest,
    current_user: dict = Depends(require_role("transporter", "admin")),
):
    if not body.permissionGranted:
        raise HTTPException(status_code=400, detail="Explicit GPS location permission is required")
    if not (-90 <= body.latitude <= 90 and -180 <= body.longitude <= 180):
        raise HTTPException(status_code=422, detail="Invalid GPS coordinates")

    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM deliveries WHERE orderId = ?", (order_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Delivery for order '{order_id}' not found")
        delivery = dict(row)

        if current_user.get("role") == "transporter" and delivery.get("transporterId") != current_user.get("id"):
            raise HTTPException(status_code=403, detail="Only the assigned transporter can push GPS updates")

        if delivery.get("deliveryStatus") in TERMINAL_STATUSES:
            raise HTTPException(status_code=409, detail="GPS tracking stopped: delivery is already completed")

        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            UPDATE deliveries
               SET currentLat = ?, currentLng = ?, gpsPermissionGranted = 1,
                   gpsUpdatedAt = ?, updatedAt = ?
             WHERE orderId = ?
            """,
            (body.latitude, body.longitude, now, now, order_id),
        )
        conn.execute(
            "INSERT INTO delivery_gps_logs (orderId, transporterId, latitude, longitude, accuracyMeters, recordedAt) VALUES (?, ?, ?, ?, ?, ?)",
            (order_id, current_user["id"], body.latitude, body.longitude, body.accuracyMeters, now),
        )
        conn.commit()
        return {
            "orderId": order_id,
            "actualGps": {"latitude": body.latitude, "longitude": body.longitude, "updatedAt": now},
            "trackingActive": True,
        }
    finally:
        conn.close()


@router.get("/{order_id}/tracking")
def get_delivery_tracking(order_id: str, current_user: dict = Depends(get_current_user)):
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM deliveries WHERE orderId = ?", (order_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Delivery for order '{order_id}' not found")
        d = dict(row)
        _authorize_delivery_access(d, current_user)
        logs = conn.execute("SELECT * FROM delivery_status_logs WHERE orderId = ? ORDER BY id ASC", (order_id,)).fetchall()

        estimated_route = None
        if None not in (d.get("pickupLat"), d.get("pickupLng"), d.get("dropLat"), d.get("dropLng")):
            estimated_route = compute_route(d["pickupLat"], d["pickupLng"], d["dropLat"], d["dropLng"], alternatives=False)

        has_actual_gps = d.get("currentLat") is not None and d.get("currentLng") is not None
        return {
            "orderId": order_id,
            "batchId": d["batchId"],
            "deliveryStatus": d["deliveryStatus"],
            "trackingActive": d["deliveryStatus"] not in TERMINAL_STATUSES and bool(d.get("gpsPermissionGranted")),
            "pickup": {"address": d.get("pickupAddress"), "latitude": d.get("pickupLat"), "longitude": d.get("pickupLng")},
            "destination": {"address": d.get("dropAddress"), "latitude": d.get("dropLat"), "longitude": d.get("dropLng")},
            "actualGps": {
                "available": has_actual_gps,
                "latitude": d.get("currentLat"),
                "longitude": d.get("currentLng"),
                "updatedAt": d.get("gpsUpdatedAt"),
                "source": "transporter_browser_gps" if has_actual_gps else None,
            },
            "estimatedRoute": estimated_route,
            "cost": {"estimatedCost": d.get("estimatedCost"), "costPerKm": d.get("costPerKm"), "transportType": d.get("transportType")},
            "statusHistory": [dict(l) for l in logs],
        }
    finally:
        conn.close()
