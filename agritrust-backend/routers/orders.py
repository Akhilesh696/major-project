"""
Orders router — /api/orders

POST /api/orders                        : Create a pending order (buyer only).
GET  /api/orders                        : List the authenticated buyer's orders.
GET  /api/orders/{oid}                  : Retrieve a single order (owner or admin).
PUT  /api/orders/{oid}/confirm          : Confirm order (simulate payment).
POST /api/orders/{oid}/initiate-payment : Start Razorpay payment session.
POST /api/orders/{oid}/verify-payment   : Verify Razorpay signature & confirm.

Price is always fetched from the database batch row (predictedPrice).
"""
import os
import uuid
import hmac
import hashlib
import logging
from datetime import datetime

from fastapi import APIRouter, HTTPException, Depends, status

from database import get_connection
from schemas import OrderCreate, OrderResponse, OrderListResponse
from routers.auth import get_current_user, require_role

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/orders", tags=["orders"])


def _row_to_dict(row) -> dict:
    return dict(row) if row else None


def _is_live_razorpay_configured() -> bool:
    return bool(
        os.getenv("RAZORPAY_KEY_ID", "").strip()
        and os.getenv("RAZORPAY_KEY_SECRET", "").strip()
    )


# ── POST /api/orders ──────────────────────────────────────────────────────────

@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def create_order(
    body: OrderCreate,
    current_user: dict = Depends(require_role("buyer")),
):
    """
    Create a pending order for a batch.
    - Price is read from the DB batch row (predictedPrice), never from the request.
    - Quantity from the request is validated: must be > 0 and ≤ batch quantity.
    - Only buyers with role='buyer' may call this endpoint.
    """
    conn = get_connection()
    try:
        # 1. Fetch batch from DB — trusted source of price and availability
        batch_row = conn.execute(
            "SELECT * FROM batches WHERE batchId = ?", (body.batchId,)
        ).fetchone()
        if not batch_row:
            raise HTTPException(status_code=404, detail=f"Batch '{body.batchId}' not found")

        batch = _row_to_dict(batch_row)

        # 2. Guard: batch must be Available
        if batch.get("status") not in ("Available", "Processing"):
            raise HTTPException(
                status_code=409,
                detail=f"Batch is not available for purchase (status: {batch['status']})",
            )

        # 3. Guard: predictedPrice must exist in DB
        price_per_unit = batch.get("predictedPrice")
        if price_per_unit is None:
            raise HTTPException(
                status_code=422,
                detail="Batch does not have a price set. ML analysis may still be pending.",
            )

        # 4. Validate requested quantity
        if body.quantity <= 0:
            raise HTTPException(status_code=422, detail="Quantity must be greater than 0")
        if body.quantity > batch["quantity"]:
            raise HTTPException(
                status_code=422,
                detail=f"Requested quantity ({body.quantity}) exceeds batch quantity ({batch['quantity']} {batch['unit']})",
            )

        # 5. Compute total using trusted DB price
        total_amount = round(price_per_unit * body.quantity, 2)

        # 6. Build order record
        order_id = f"ORD-{uuid.uuid4().hex[:10].upper()}"
        now = datetime.utcnow().isoformat()

        conn.execute(
            """
            INSERT INTO orders
              (orderId, batchId, buyerId, buyerEmail, farmerEmail,
               cropType, quantity, unit, pricePerUnit, totalAmount,
               status, createdAt)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_id,
                batch["batchId"],
                current_user["id"],
                current_user["email"],
                batch.get("farmerEmail"),
                batch["cropType"],
                body.quantity,
                batch["unit"],
                price_per_unit,
                total_amount,
                "Pending",
                now,
            ),
        )
        conn.commit()

        row = conn.execute(
            "SELECT * FROM orders WHERE orderId = ?", (order_id,)
        ).fetchone()
        logger.info(
            "Order %s created by buyer %s for batch %s (₹%s)",
            order_id, current_user["email"], batch["batchId"], total_amount,
        )
        return _row_to_dict(row)

    except HTTPException:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        logger.error("Order creation failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Order creation failed: {exc}")
    finally:
        conn.close()


# ── GET /api/orders ───────────────────────────────────────────────────────────

@router.get("", response_model=OrderListResponse)
def list_orders(
    current_user: dict = Depends(get_current_user),
):
    """
    Return orders for the authenticated user.
    - Buyers see only their own orders.
    - Admins see all orders.
    """
    conn = get_connection()
    try:
        role = current_user.get("role")
        if role == "admin":
            rows = conn.execute(
                "SELECT * FROM orders ORDER BY createdAt DESC"
            ).fetchall()
        elif role == "buyer":
            rows = conn.execute(
                "SELECT * FROM orders WHERE buyerId = ? ORDER BY createdAt DESC",
                (current_user["id"],),
            ).fetchall()
        else:
            # Farmers have no orders
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Farmers do not have orders",
            )

        orders = [_row_to_dict(r) for r in rows]
        return {"orders": orders, "total": len(orders)}
    finally:
        conn.close()


# ── GET /api/orders/{order_id} ────────────────────────────────────────────────

@router.get("/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: str,
    current_user: dict = Depends(get_current_user),
):
    """
    Retrieve a single order by its orderId string.
    - Buyers may only fetch their own orders.
    - Admins may fetch any order.
    - Farmers are denied (403).
    """
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM orders WHERE orderId = ?", (order_id,)
        ).fetchone()

        if not row:
            raise HTTPException(status_code=404, detail=f"Order '{order_id}' not found")

        order = _row_to_dict(row)
        role = current_user.get("role")

        if role == "farmer":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Farmers cannot access orders",
            )
        if role == "buyer" and order["buyerId"] != current_user["id"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: this order belongs to another buyer",
            )

        return order
    finally:
        conn.close()


# ── PUT /api/orders/{order_id}/confirm ────────────────────────────────────────

@router.put("/{order_id}/confirm", response_model=OrderResponse)
def confirm_order(
    order_id: str,
    current_user: dict = Depends(get_current_user),
):
    """
    Confirm an order upon successful simulated payment.
    Atomically updates:
      - Order status: Pending -> Completed
      - Associated batch status: Available -> Purchased
    Prevents duplicate purchases.
    Rolls back both updates if either fails.
    Authorized for the order's buyer or an admin.
    """
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM orders WHERE orderId = ?", (order_id,)
        ).fetchone()

        if not row:
            raise HTTPException(status_code=404, detail=f"Order '{order_id}' not found")

        order = _row_to_dict(row)
        role = current_user.get("role")

        if role == "farmer":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Farmers cannot confirm orders",
            )
        if role == "buyer" and order["buyerId"] != current_user.get("id"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: this order belongs to another buyer",
            )
        if _is_live_razorpay_configured() and role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Live payment mode is active; use /verify-payment with a valid Razorpay signature",
            )

        if order["status"] == "Completed":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Order has already been confirmed",
            )
        if order["status"] != "Pending":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Order is not in pending state (status: {order['status']})",
            )

        batch_row = conn.execute(
            "SELECT * FROM batches WHERE batchId = ?", (order["batchId"],)
        ).fetchone()

        if not batch_row:
            raise HTTPException(
                status_code=404,
                detail=f"Associated batch '{order['batchId']}' not found",
            )

        batch = _row_to_dict(batch_row)

        if batch.get("status") == "Purchased":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Batch has already been purchased",
            )
        if batch.get("status") not in ("Available", "Processing"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Batch is not available for purchase (status: {batch.get('status')})",
            )

        now = datetime.utcnow().isoformat()

        # Atomically update order and batch
        cur_order = conn.execute(
            "UPDATE orders SET status = ?, updatedAt = ? WHERE orderId = ? AND status = 'Pending'",
            ("Completed", now, order_id),
        )
        if cur_order.rowcount != 1:
            conn.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Failed to update order; possible concurrent modification",
            )

        cur_batch = conn.execute(
            "UPDATE batches SET status = ?, updatedAt = ? WHERE batchId = ?",
            ("Purchased", now, order["batchId"]),
        )
        if cur_batch.rowcount != 1:
            conn.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Failed to update batch status",
            )

        # Sync on-chain status to Purchased if smart contract is configured
        try:
            from services.blockchain import update_batch_status_on_chain
            chain_res = update_batch_status_on_chain(order["batchId"], "Purchased")
            if chain_res.get("success") and chain_res.get("txHash"):
                conn.execute(
                    "UPDATE batches SET blockchainTxHash = ? WHERE batchId = ?",
                    (chain_res.get("txHash"), order["batchId"]),
                )
        except Exception as bc_err:
            logger.warning("Blockchain status sync skipped for order confirmation: %s", bc_err)

        conn.commit()

        updated_order_row = conn.execute(
            "SELECT * FROM orders WHERE orderId = ?", (order_id,)
        ).fetchone()
        logger.info(
            "Order %s confirmed (Completed) and batch %s marked as Purchased",
            order_id, order["batchId"]
        )
        return _row_to_dict(updated_order_row)

    except HTTPException:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        logger.error("Error confirming order %s: %s", order_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database error during order confirmation: {str(exc)}",
        )
    finally:
        conn.close()


# ── Razorpay: Initiate Payment ────────────────────────────────────────────────

@router.post("/{order_id}/initiate-payment")
def initiate_payment(order_id: str, current_user: dict = Depends(get_current_user)):
    """
    Create a Razorpay order for payment.
    Returns razorpay_order_id + amount for frontend checkout.
    Falls back to simulation if Razorpay keys not configured.
    """
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM orders WHERE orderId = ?", (order_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Order '{order_id}' not found")

        order = _row_to_dict(row)
        role = current_user.get("role")

        if role == "buyer" and order["buyerId"] != current_user.get("id"):
            raise HTTPException(status_code=403, detail="Access denied: not your order")

        if order["status"] != "Pending":
            raise HTTPException(status_code=409, detail=f"Order is not pending (status: {order['status']})")

        rzp_key_id     = os.getenv("RAZORPAY_KEY_ID", "").strip()
        rzp_key_secret = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
        amount_paise   = int(float(order["totalAmount"]) * 100)

        if rzp_key_id and rzp_key_secret:
            try:
                import razorpay
                client = razorpay.Client(auth=(rzp_key_id, rzp_key_secret))
                rzp_order = client.order.create({
                    "amount":   amount_paise,
                    "currency": "INR",
                    "receipt":  order_id,
                    "notes":    {"agritrust_order_id": order_id},
                })
                logger.info("Razorpay order created: %s for order %s", rzp_order["id"], order_id)
                return {
                    "razorpay_order_id": rzp_order["id"],
                    "amount":            float(order["totalAmount"]),
                    "amount_paise":      amount_paise,
                    "currency":          "INR",
                    "key_id":            rzp_key_id,
                    "order_id":          order_id,
                    "mode":              "live",
                }
            except ImportError:
                logger.error("razorpay package not installed while live keys are configured")
                raise HTTPException(status_code=502, detail="Razorpay SDK not installed on server")
            except Exception as rzp_err:
                logger.error("Razorpay API error: %s", rzp_err)
                raise HTTPException(status_code=502, detail=f"Razorpay order creation failed: {rzp_err}")

        # ── Simulation mode (only when Razorpay keys are NOT configured) ──
        if os.getenv("ALLOW_PAYMENT_SIMULATION", "true").lower() != "true":
            raise HTTPException(status_code=503, detail="Payment gateway not configured")
        sim_rzp_id = f"order_sim_{uuid.uuid4().hex[:16]}"
        logger.info("Simulated Razorpay order %s for order %s", sim_rzp_id, order_id)
        return {
            "razorpay_order_id": sim_rzp_id,
            "amount":            float(order["totalAmount"]),
            "amount_paise":      amount_paise,
            "currency":          "INR",
            "key_id":            "rzp_test_simulation",
            "order_id":          order_id,
            "mode":              "simulation",
        }
    finally:
        conn.close()


# ── Razorpay: Verify Payment ──────────────────────────────────────────────────

@router.post("/{order_id}/verify-payment")
def verify_payment(order_id: str, body: dict, current_user: dict = Depends(get_current_user)):
    """
    Verify Razorpay payment signature and confirm the order.
    In simulation mode (no keys set), auto-approves if razorpay_order_id starts with 'order_sim_'.
    """
    rzp_order_id   = body.get("razorpay_order_id", "")
    rzp_payment_id = body.get("razorpay_payment_id", "")
    rzp_signature  = body.get("razorpay_signature", "")

    rzp_key_secret = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
    live_mode      = _is_live_razorpay_configured()

    # ── Simulation mode: ONLY allowed when live Razorpay keys are NOT configured ──
    if not live_mode:
        if os.getenv("ALLOW_PAYMENT_SIMULATION", "true").lower() != "true":
            raise HTTPException(status_code=503, detail="Razorpay not configured and simulation is disabled")
        if not rzp_order_id.startswith("order_sim_"):
            raise HTTPException(status_code=400, detail="Invalid simulated order id")
        logger.info("Simulation payment accepted for order %s", order_id)
        return _confirm_and_respond(order_id, current_user, "simulation")

    # ── Live mode: strictly reject simulated payloads & verify HMAC-SHA256 ──
    if rzp_order_id.startswith("order_sim_"):
        raise HTTPException(status_code=400, detail="Simulated payments are disabled in live Razorpay mode")
    if not rzp_order_id or not rzp_payment_id or not rzp_signature:
        raise HTTPException(status_code=400, detail="Missing razorpay_order_id, razorpay_payment_id, or razorpay_signature")

    msg      = f"{rzp_order_id}|{rzp_payment_id}".encode()
    expected = hmac.new(rzp_key_secret.encode(), msg, hashlib.sha256).hexdigest()

    if not hmac.compare_digest(expected, rzp_signature):
        logger.warning("Payment signature mismatch for order %s", order_id)
        raise HTTPException(status_code=400, detail="Payment verification failed — invalid signature")

    logger.info("Payment verified for order %s (payment %s)", order_id, rzp_payment_id)
    return _confirm_and_respond(order_id, current_user, rzp_payment_id)


def _confirm_and_respond(order_id: str, current_user: dict, payment_ref: str) -> dict:
    """Shared helper: confirm order + mark batch Purchased after payment."""
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM orders WHERE orderId = ?", (order_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Order '{order_id}' not found")

        order = _row_to_dict(row)
        role  = current_user.get("role")

        if role == "buyer" and order["buyerId"] != current_user.get("id"):
            raise HTTPException(status_code=403, detail="Access denied")
        if order["status"] == "Completed":
            raise HTTPException(status_code=409, detail="Order already completed")

        batch_row = conn.execute(
            "SELECT status FROM batches WHERE batchId = ?", (order["batchId"],)
        ).fetchone()
        if not batch_row:
            raise HTTPException(status_code=404, detail=f"Associated batch '{order['batchId']}' not found")
        if batch_row["status"] == "Purchased":
            raise HTTPException(status_code=409, detail="Batch has already been purchased")

        now = datetime.utcnow().isoformat()

        conn.execute(
            "UPDATE orders SET status = ?, updatedAt = ? WHERE orderId = ? AND status = 'Pending'",
            ("Completed", now, order_id)
        )
        conn.execute(
            "UPDATE batches SET status = ?, updatedAt = ? WHERE batchId = ?",
            ("Purchased", now, order["batchId"])
        )

        # Sync on-chain status to Purchased if smart contract is configured
        try:
            from services.blockchain import update_batch_status_on_chain
            chain_res = update_batch_status_on_chain(order["batchId"], "Purchased")
            if chain_res.get("success") and chain_res.get("txHash"):
                conn.execute(
                    "UPDATE batches SET blockchainTxHash = ? WHERE batchId = ?",
                    (chain_res.get("txHash"), order["batchId"]),
                )
        except Exception as bc_err:
            logger.warning("Blockchain status sync skipped for payment verification: %s", bc_err)

        conn.commit()

        updated = _row_to_dict(conn.execute(
            "SELECT * FROM orders WHERE orderId = ?", (order_id,)
        ).fetchone())
        updated["payment_ref"] = payment_ref
        return updated

    except HTTPException:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        conn.close()


# ── POST /api/orders/{order_id}/confirm-receipt ───────────────────────────────

@router.post("/{order_id}/confirm-receipt")
def confirm_order_receipt(
    order_id: str,
    current_user: dict = Depends(require_role("buyer")),
):
    """Buyer confirms physical receipt of the order and marks batch Delivered."""
    conn = get_connection()
    try:
        order = conn.execute(
            "SELECT * FROM orders WHERE orderId = ?", (order_id,)
        ).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        if order["buyerId"] != current_user["id"]:
            raise HTTPException(status_code=403, detail="Not authorized to confirm this order")
        if order["status"] not in ("Completed", "Confirmed", "Paid", "Delivered"):
            raise HTTPException(status_code=400, detail="Only confirmed/paid orders can be marked as received")

        now = datetime.utcnow().isoformat()
        conn.execute(
            "UPDATE batches SET status = 'Delivered' WHERE batchId = ?",
            (order["batchId"],),
        )
        conn.execute(
            """
            INSERT INTO audit_logs (actorId, actorRole, action, targetType, targetId, details, createdAt)
            VALUES (?, ?, 'ORDER_RECEIPT_CONFIRMED', 'order', ?, ?, ?)
            """,
            (
                current_user["id"],
                current_user["role"],
                order_id,
                f"Buyer confirmed receipt for batch {order['batchId']}",
                now,
            ),
        )
        conn.commit()
        updated = _row_to_dict(
            conn.execute("SELECT * FROM orders WHERE orderId = ?", (order_id,)).fetchone()
        )
        updated["batchStatus"] = "Delivered"
        return updated
    finally:
        conn.close()


# ── POST /api/orders/{order_id}/dispute ───────────────────────────────────────

@router.post("/{order_id}/dispute", status_code=status.HTTP_201_CREATED)
def raise_order_dispute(
    order_id: str,
    body: dict,
    current_user: dict = Depends(require_role("buyer")),
):
    """Buyer raises a quality or delivery dispute for an order."""
    reason = str((body or {}).get("reason", "")).strip()
    if len(reason) < 5:
        raise HTTPException(status_code=400, detail="Dispute reason must be at least 5 characters")

    conn = get_connection()
    try:
        order = conn.execute(
            "SELECT * FROM orders WHERE orderId = ?", (order_id,)
        ).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        if order["buyerId"] != current_user["id"]:
            raise HTTPException(status_code=403, detail="Not authorized to dispute this order")

        now = datetime.utcnow().isoformat()
        dispute_code = f"DSP-{uuid.uuid4().hex[:8].upper()}"
        cur = conn.execute(
            """
            INSERT INTO disputes (disputeCode, orderId, batchId, raisedById, reason, status, createdAt)
            VALUES (?, ?, ?, ?, ?, 'Open', ?)
            """,
            (dispute_code, order_id, order["batchId"], current_user["id"], reason, now),
        )
        conn.execute(
            """
            INSERT INTO audit_logs (actorId, actorRole, action, targetType, targetId, details, createdAt)
            VALUES (?, ?, 'DISPUTE_RAISED', 'dispute', ?, ?, ?)
            """,
            (current_user["id"], current_user["role"], dispute_code, reason[:200], now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM disputes WHERE id = ?", (cur.lastrowid,)).fetchone()
        return _row_to_dict(row)
    finally:
        conn.close()

