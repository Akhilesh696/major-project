"""
Admin router — /api/admin
Provides live stats, user list, and batch overview for the Admin Dashboard.
All endpoints require admin role.
"""
import logging
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status
from database import get_connection
from routers.auth import get_current_user, hash_password
from schemas import AdminUserCreate, UserResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin", tags=["admin"])


def require_admin(current_user: dict = Depends(get_current_user)) -> dict:
    if current_user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    return current_user


@router.get("/stats")
def get_stats(current_user: dict = Depends(require_admin)):
    """Live platform statistics for Admin Dashboard."""
    conn = get_connection()
    try:
        total_users    = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        total_batches  = conn.execute("SELECT COUNT(*) FROM batches").fetchone()[0]
        total_orders   = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        total_revenue  = conn.execute(
            "SELECT COALESCE(SUM(totalAmount), 0) FROM orders WHERE status = 'Completed'"
        ).fetchone()[0]
        farmers        = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'farmer'").fetchone()[0]
        buyers         = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'buyer'").fetchone()[0]
        inspectors     = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'inspector'").fetchone()[0]
        pending_batches   = conn.execute("SELECT COUNT(*) FROM batches WHERE status = 'Processing'").fetchone()[0]
        available_batches = conn.execute("SELECT COUNT(*) FROM batches WHERE status = 'Available'").fetchone()[0]
        sold_batches      = conn.execute("SELECT COUNT(*) FROM batches WHERE status = 'Purchased'").fetchone()[0]
        pending_orders    = conn.execute("SELECT COUNT(*) FROM orders WHERE status = 'Pending'").fetchone()[0]
        completed_orders  = conn.execute("SELECT COUNT(*) FROM orders WHERE status = 'Completed'").fetchone()[0]
        blockchain_txs    = conn.execute(
            "SELECT COUNT(*) FROM batches WHERE blockchainTxHash IS NOT NULL AND blockchainTxHash != ''"
        ).fetchone()[0]

        return {
            "totalUsers":       total_users,
            "totalBatches":     total_batches,
            "totalOrders":      total_orders,
            "totalRevenue":     round(float(total_revenue), 2),
            "farmers":          farmers,
            "buyers":           buyers,
            "inspectors":       inspectors,
            "pendingBatches":   pending_batches,
            "availableBatches": available_batches,
            "soldBatches":      sold_batches,
            "pendingOrders":    pending_orders,
            "completedOrders":  completed_orders,
            "blockchainTxCount": blockchain_txs,
        }
    finally:
        conn.close()


@router.get("/users")
def get_all_users(current_user: dict = Depends(require_admin)):
    """All registered users (excluding password hashes)."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, name, email, role, status, location, createdAt FROM users ORDER BY createdAt DESC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@router.get("/batches")
def get_all_batches(current_user: dict = Depends(require_admin)):
    """All batches for admin overview."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM batches ORDER BY createdAt DESC LIMIT 100"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@router.get("/orders")
def get_all_orders(current_user: dict = Depends(require_admin)):
    """All orders for admin overview."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM orders ORDER BY createdAt DESC LIMIT 100"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@router.put("/users/{user_id}/status")
def update_user_status(user_id: int, body: dict, current_user: dict = Depends(require_admin)):
    """Activate or deactivate a user account."""
    new_status = body.get("status")
    if new_status not in ("active", "inactive"):
        raise HTTPException(400, "status must be 'active' or 'inactive'")
    conn = get_connection()
    try:
        result = conn.execute(
            "UPDATE users SET status = ? WHERE id = ?", (new_status, user_id)
        )
        if result.rowcount == 0:
            raise HTTPException(404, f"User {user_id} not found")
        conn.commit()
        return {"message": f"User {user_id} status updated to {new_status}"}
    finally:
        conn.close()


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user_by_admin(body: AdminUserCreate, current_user: dict = Depends(require_admin)):
    """Securely create a user account (including admin or inspector) by an authenticated admin."""
    if len(body.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")

    conn = get_connection()
    try:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (body.email,)).fetchone()
        if existing:
            raise HTTPException(status_code=400, detail="Email already registered")

        now = datetime.utcnow().isoformat()
        password_hash = hash_password(body.password)
        cursor = conn.execute(
            """
            INSERT INTO users (name, email, password_hash, role, location, status, createdAt)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (body.name, body.email, password_hash, body.role, body.location or "", "active", now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE id = ?", (cursor.lastrowid,)).fetchone()
        u = dict(row)
        logger.info("Admin %s created user %s with role %s", current_user["email"], body.email, body.role)
        return UserResponse(
            id=u["id"],
            name=u["name"],
            email=u["email"],
            role=u["role"],
            location=u.get("location"),
            status=u["status"],
            createdAt=u.get("createdAt"),
        )
    finally:
        conn.close()


@router.get("/disputes")
def list_disputes(current_user: dict = Depends(require_admin)):
    """List all buyer disputes for Admin review."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT d.*, u.name AS raisedByName, u.email AS raisedByEmail
            FROM disputes d
            LEFT JOIN users u ON d.raisedById = u.id
            ORDER BY d.id DESC
            """
        ).fetchall()
        return {"disputes": [dict(r) for r in rows]}
    finally:
        conn.close()


@router.put("/disputes/{dispute_id}")
def update_dispute(
    dispute_id: int,
    body: dict,
    current_user: dict = Depends(require_admin),
):
    """Admin updates dispute status ('UnderReview', 'Resolved', 'Rejected') and resolution."""
    allowed_statuses = {"Open", "UnderReview", "Resolved", "Rejected"}
    new_status = str((body or {}).get("status", "")).strip()
    resolution = str((body or {}).get("resolution", "")).strip()
    if new_status not in allowed_statuses:
        raise HTTPException(status_code=400, detail=f"Status must be one of {sorted(allowed_statuses)}")

    conn = get_connection()
    try:
        existing = conn.execute("SELECT * FROM disputes WHERE id = ?", (dispute_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Dispute not found")

        now = datetime.utcnow().isoformat()
        conn.execute(
            """
            UPDATE disputes
            SET status = ?, resolution = ?, resolvedById = ?, updatedAt = ?
            WHERE id = ?
            """,
            (new_status, resolution or existing["resolution"], current_user["id"], now, dispute_id),
        )
        conn.execute(
            """
            INSERT INTO audit_logs (actorId, actorRole, action, targetType, targetId, details, createdAt)
            VALUES (?, ?, 'DISPUTE_UPDATED', 'dispute', ?, ?, ?)
            """,
            (
                current_user["id"],
                current_user["role"],
                existing["disputeCode"],
                f"Status -> {new_status}: {resolution[:160]}",
                now,
            ),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM disputes WHERE id = ?", (dispute_id,)).fetchone()
        return dict(updated)
    finally:
        conn.close()


@router.get("/audit-logs")
def list_audit_logs(limit: int = 100, current_user: dict = Depends(require_admin)):
    """List recent immutable system audit logs."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?",
            (min(max(limit, 1), 500),),
        ).fetchall()
        return {"audit_logs": [dict(r) for r in rows]}
    finally:
        conn.close()
