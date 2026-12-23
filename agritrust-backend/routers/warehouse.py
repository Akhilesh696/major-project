"""
Module 11: Warehouse & Cold-Chain Management Router.
Supports warehouse registration, batch receiving, storage inventory, manual/external
temperature & humidity logging with cold-chain alerts, and dispatch.
Explicitly marks sensorMode='manual_entry' (software-only; never fakes physical sensors).
"""
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from database import get_connection
from routers.auth import get_current_user, require_role

router = APIRouter(prefix="/api/warehouse", tags=["Warehouse & Cold-Chain"])


class WarehouseRegister(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    location: str = Field(..., min_length=2, max_length=200)
    capacityKg: float = Field(default=10000.0, gt=0)


class WarehouseReceiveRequest(BaseModel):
    warehouseId: int
    batchId: str
    quantityKg: float = Field(..., gt=0)
    temperatureC: Optional[float] = None
    humidityPct: Optional[float] = Field(default=None, ge=0, le=100)
    sensorMode: str = Field(default="manual_entry")


class EnvironmentUpdate(BaseModel):
    temperatureC: float
    humidityPct: float = Field(..., ge=0, le=100)
    sensorMode: str = Field(default="manual_entry")


def _compute_storage_alert(temp_c: Optional[float], humidity_pct: Optional[float]) -> Optional[str]:
    alerts = []
    if temp_c is not None and (temp_c < 2.0 or temp_c > 15.0):
        alerts.append(f"Cold-chain temperature out of 2–15°C range ({temp_c}°C)")
    if humidity_pct is not None and (humidity_pct < 65.0 or humidity_pct > 95.0):
        alerts.append(f"Humidity out of 65–95% range ({humidity_pct}%)")
    return "; ".join(alerts) if alerts else None


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_warehouse(
    payload: WarehouseRegister,
    current_user: dict = Depends(require_role("warehouse", "admin")),
):
    conn = get_connection()
    try:
        now = datetime.now(timezone.utc).isoformat()
        cur = conn.execute(
            "INSERT INTO warehouses (managerId, name, location, capacityKg, createdAt) VALUES (?, ?, ?, ?, ?)",
            (current_user["id"], payload.name.strip(), payload.location.strip(), payload.capacityKg, now),
        )
        conn.execute(
            "INSERT INTO audit_logs (actorId, actorRole, action, targetType, targetId, details, createdAt) VALUES (?, ?, 'WAREHOUSE_REGISTER', 'warehouse', ?, ?, ?)",
            (current_user["id"], current_user["role"], str(cur.lastrowid), payload.name, now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM warehouses WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)
    finally:
        conn.close()


@router.post("/receive", status_code=status.HTTP_201_CREATED)
def receive_batch(
    payload: WarehouseReceiveRequest,
    current_user: dict = Depends(require_role("warehouse", "admin")),
):
    conn = get_connection()
    try:
        wh = conn.execute("SELECT * FROM warehouses WHERE id = ?", (payload.warehouseId,)).fetchone()
        if not wh:
            raise HTTPException(status_code=404, detail="Warehouse not found")
        batch = conn.execute("SELECT * FROM batches WHERE batchId = ?", (payload.batchId,)).fetchone()
        if not batch:
            raise HTTPException(status_code=404, detail=f"Batch '{payload.batchId}' not found")

        existing = conn.execute("SELECT id FROM warehouse_inventory WHERE batchId = ?", (payload.batchId,)).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail=f"Batch '{payload.batchId}' is already in warehouse inventory")

        alert = _compute_storage_alert(payload.temperatureC, payload.humidityPct)
        now = datetime.now(timezone.utc).isoformat()
        cur = conn.execute(
            """
            INSERT INTO warehouse_inventory
              (warehouseId, batchId, quantityKg, storageStatus, temperatureC, humidityPct, sensorMode, alertMessage, receivedAt, updatedAt)
            VALUES (?, ?, ?, 'Stored', ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.warehouseId,
                payload.batchId,
                payload.quantityKg,
                payload.temperatureC,
                payload.humidityPct,
                payload.sensorMode,
                alert,
                now,
                now,
            ),
        )
        conn.execute(
            "INSERT INTO audit_logs (actorId, actorRole, action, targetType, targetId, details, createdAt) VALUES (?, ?, 'WAREHOUSE_RECEIVE', 'batch', ?, ?, ?)",
            (current_user["id"], current_user["role"], payload.batchId, f"Stored at warehouse #{payload.warehouseId}", now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM warehouse_inventory WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)
    finally:
        conn.close()


@router.put("/{batch_id}/environment")
def update_storage_environment(
    batch_id: str,
    payload: EnvironmentUpdate,
    current_user: dict = Depends(require_role("warehouse", "admin")),
):
    conn = get_connection()
    try:
        inv = conn.execute("SELECT * FROM warehouse_inventory WHERE batchId = ?", (batch_id,)).fetchone()
        if not inv:
            raise HTTPException(status_code=404, detail=f"Batch '{batch_id}' not found in warehouse inventory")
        alert = _compute_storage_alert(payload.temperatureC, payload.humidityPct)
        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            UPDATE warehouse_inventory
            SET temperatureC = ?, humidityPct = ?, sensorMode = ?, alertMessage = ?, updatedAt = ?
            WHERE batchId = ?
            """,
            (payload.temperatureC, payload.humidityPct, payload.sensorMode, alert, now, batch_id),
        )
        conn.commit()
        return dict(conn.execute("SELECT * FROM warehouse_inventory WHERE batchId = ?", (batch_id,)).fetchone())
    finally:
        conn.close()


@router.put("/{batch_id}/dispatch")
def dispatch_batch(
    batch_id: str,
    current_user: dict = Depends(require_role("warehouse", "admin")),
):
    conn = get_connection()
    try:
        inv = conn.execute("SELECT * FROM warehouse_inventory WHERE batchId = ?", (batch_id,)).fetchone()
        if not inv:
            raise HTTPException(status_code=404, detail=f"Batch '{batch_id}' not found in warehouse inventory")
        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            "UPDATE warehouse_inventory SET storageStatus = 'Dispatched', dispatchedAt = ?, updatedAt = ? WHERE batchId = ?",
            (now, now, batch_id),
        )
        conn.execute(
            "INSERT INTO audit_logs (actorId, actorRole, action, targetType, targetId, details, createdAt) VALUES (?, ?, 'WAREHOUSE_DISPATCH', 'batch', ?, ?, ?)",
            (current_user["id"], current_user["role"], batch_id, "Dispatched from warehouse", now),
        )
        conn.commit()
        return dict(conn.execute("SELECT * FROM warehouse_inventory WHERE batchId = ?", (batch_id,)).fetchone())
    finally:
        conn.close()


@router.get("/inventory")
def list_warehouse_inventory(current_user: dict = Depends(get_current_user)):
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT wi.*, w.name AS warehouseName, w.location AS warehouseLocation
            FROM warehouse_inventory wi
            JOIN warehouses w ON w.id = wi.warehouseId
            ORDER BY wi.id DESC
            """
        ).fetchall()
        return {"inventory": [dict(r) for r in rows]}
    finally:
        conn.close()
