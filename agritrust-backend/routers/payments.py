"""
Payments Router — /api/payments
- POST /api/payments/create-order     : Buyer creates DB order + Razorpay order (server-side pricing)
- POST /api/payments/verify           : Verify Razorpay signature + API status -> mark Paid + sync blockchain
- POST /api/payments/webhook          : Verify X-Razorpay-Signature, enforce idempotency, handle events
- POST /api/payments/refund           : Admin-authorized refund via Razorpay Refund API
- GET  /api/payments                  : List payment history (buyer's own or admin's all)
- GET  /api/payments/order/{order_id} : Get payment record(s) for an order
- GET  /api/payments/{payment_id}     : Get a single payment by Razorpay payment ID or internal ID
"""
import json
import uuid
import hashlib
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Depends, Request, Header, status
from pydantic import BaseModel

from database import get_connection
from routers.auth import get_current_user, require_role
from services.payment import (
    calculate_order_totals,
    create_razorpay_order,
    verify_payment_signature_and_fetch,
    verify_webhook_signature,
    issue_razorpay_refund,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/payments", tags=["payments"])

_UPI_STATE_MAP = {
    "Created": "CREATED",
    "Authorized": "PENDING",
    "Captured": "SUCCESS",
    "Failed": "FAILED",
    "Cancelled": "CANCELLED",
    "Refunded": "REFUNDED",
}


def _enrich_payment(row_dict: dict) -> dict:
    row_dict["upiStatus"] = _UPI_STATE_MAP.get(row_dict.get("paymentStatus"), "PENDING")
    return row_dict


class CreatePaymentOrderRequest(BaseModel):
    batchId: str
    quantity: float


class VerifyPaymentRequest(BaseModel):
    orderId: str
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


class RefundRequest(BaseModel):
    paymentId: str  # razorpayPaymentId
    amount: Optional[float] = None  # INR; defaults to full payment amount
    reason: Optional[str] = "Admin-authorized refund"


def _sync_blockchain_purchase(conn, batch_id: str) -> str:
    """Non-blocking blockchain order sync; returns Confirmed or RetryNeeded."""
    try:
        from services.blockchain import update_batch_status_on_chain
        from routers.blockchain import record_confirmed_tx
        res = update_batch_status_on_chain(batch_id, "Purchased")
        if res.get("success") and res.get("txHash"):
            conn.execute(
                "UPDATE batches SET blockchainTxHash = ? WHERE batchId = ?",
                (res["txHash"], batch_id),
            )
            record_confirmed_tx(
                batch_id=batch_id,
                tx_hash=res["txHash"],
                contract_address=res.get("contractAddress") or "",
                network_id=res.get("chainId"),
                block_number=res.get("blockNumber"),
                action="updateBatchStatus(Purchased)",
            )
            return "Confirmed"
    except Exception as exc:
        logger.warning("Blockchain sync deferred for batch %s: %s", batch_id, exc)
    return "RetryNeeded"


@router.post("/create-order", status_code=status.HTTP_201_CREATED)
def create_payment_order(
    body: CreatePaymentOrderRequest,
    current_user: dict = Depends(require_role("buyer")),
):
    conn = get_connection()
    try:
        batch_row = conn.execute("SELECT * FROM batches WHERE batchId = ?", (body.batchId,)).fetchone()
        if not batch_row:
            raise HTTPException(status_code=404, detail=f"Batch '{body.batchId}' not found")
        batch = dict(batch_row)

        if batch.get("status") not in ("Available", "Processing"):
            raise HTTPException(status_code=409, detail=f"Batch is not available (status: {batch.get('status')})")

        price_per_unit = batch.get("predictedPrice")
        if price_per_unit is None:
            raise HTTPException(status_code=422, detail="Batch price is not set yet")

        if body.quantity <= 0 or body.quantity > batch["quantity"]:
            raise HTTPException(
                status_code=422,
                detail=f"Invalid quantity ({body.quantity}); must be > 0 and <= {batch['quantity']}",
            )

        totals = calculate_order_totals(price_per_unit, body.quantity)
        order_id = f"ORD-{uuid.uuid4().hex[:10].upper()}"
        now = datetime.now(timezone.utc).isoformat()

        # Create Razorpay order on server
        rzp_res = create_razorpay_order(
            order_id=order_id,
            amount_paise=totals["amountPaise"],
            currency=totals["currency"],
            notes={"agritrust_order_id": order_id, "batch_id": batch["batchId"]},
        )
        rzp_order = rzp_res["razorpayOrder"]

        conn.execute(
            """
            INSERT INTO orders
              (orderId, batchId, buyerId, buyerEmail, farmerEmail,
               cropType, quantity, unit, pricePerUnit, totalAmount, status, createdAt)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?)
            """,
            (
                order_id, batch["batchId"], current_user["id"], current_user["email"],
                batch.get("farmerEmail"), batch["cropType"], body.quantity, batch["unit"],
                price_per_unit, totals["totalAmount"], now,
            ),
        )
        conn.execute(
            """
            INSERT INTO payments
              (orderId, buyerId, farmerId, razorpayOrderId, amount, amountPaise,
               currency, paymentStatus, paymentMode, transactionTimestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'Created', ?, ?)
            """,
            (
                order_id, current_user["id"], batch.get("userId"), rzp_order["id"],
                totals["totalAmount"], totals["amountPaise"], totals["currency"],
                rzp_res["mode"], now,
            ),
        )
        conn.commit()

        return {
            "orderId": order_id,
            "batchId": batch["batchId"],
            "cropType": batch["cropType"],
            "quantity": body.quantity,
            "unit": batch["unit"],
            "pricePerUnit": price_per_unit,
            "productTotal": totals["productTotal"],
            "deliveryCharge": totals["deliveryCharge"],
            "totalAmount": totals["totalAmount"],
            "amountPaise": totals["amountPaise"],
            "currency": totals["currency"],
            "razorpayOrderId": rzp_order["id"],
            "keyId": rzp_res["keyId"],
            "mode": rzp_res["mode"],
            "paymentStatus": "Created",
            "upiStatus": "CREATED",
        }
    except HTTPException:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        logger.error("Failed to create payment order: %s", exc)
        raise HTTPException(status_code=500, detail=f"Payment order creation failed: {exc}")
    finally:
        conn.close()


@router.post("/verify")
def verify_payment(
    body: VerifyPaymentRequest,
    current_user: dict = Depends(require_role("buyer", "admin")),
):
    conn = get_connection()
    try:
        order_row = conn.execute("SELECT * FROM orders WHERE orderId = ?", (body.orderId,)).fetchone()
        if not order_row:
            raise HTTPException(status_code=404, detail=f"Order '{body.orderId}' not found")
        order = dict(order_row)

        if current_user.get("role") == "buyer" and order["buyerId"] != current_user["id"]:
            raise HTTPException(status_code=403, detail="Access denied: not your order")

        pmt_row = conn.execute(
            "SELECT * FROM payments WHERE orderId = ? AND razorpayOrderId = ?",
            (body.orderId, body.razorpay_order_id),
        ).fetchone()
        if not pmt_row:
            raise HTTPException(status_code=404, detail="Matching Razorpay payment order not found")
        pmt = dict(pmt_row)

        if pmt["paymentStatus"] == "Captured" or order["status"] == "Completed":
            raise HTTPException(status_code=409, detail="Payment already verified and captured")

        verified = verify_payment_signature_and_fetch(
            razorpay_order_id=body.razorpay_order_id,
            razorpay_payment_id=body.razorpay_payment_id,
            razorpay_signature=body.razorpay_signature,
            expected_amount_paise=pmt["amountPaise"],
            expected_currency=pmt["currency"],
        )

        now = datetime.now(timezone.utc).isoformat()
        sync_status = _sync_blockchain_purchase(conn, order["batchId"])

        conn.execute(
            """
            UPDATE payments
               SET razorpayPaymentId = ?, paymentMethod = ?, paymentStatus = 'Captured',
                   signatureVerified = 1, blockchainSyncStatus = ?, updatedAt = ?
             WHERE id = ?
            """,
            (verified["razorpayPaymentId"], verified["method"], sync_status, now, pmt["id"]),
        )
        conn.execute(
            "UPDATE orders SET status = 'Completed', updatedAt = ? WHERE orderId = ?",
            (now, order["orderId"]),
        )
        conn.execute(
            "UPDATE batches SET status = 'Purchased', updatedAt = ? WHERE batchId = ?",
            (now, order["batchId"]),
        )
        conn.commit()

        return {
            "verified": True,
            "orderId": order["orderId"],
            "batchId": order["batchId"],
            "razorpayPaymentId": verified["razorpayPaymentId"],
            "razorpayOrderId": verified["razorpayOrderId"],
            "paymentMethod": verified["method"],
            "paymentStatus": "Captured",
            "upiStatus": "SUCCESS",
            "orderStatus": "Completed",
            "blockchainSyncStatus": sync_status,
            "mode": verified["mode"],
        }
    except HTTPException:
        conn.rollback()
        raise
    finally:
        conn.close()


@router.post("/webhook")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: Optional[str] = Header(None),
    x_razorpay_event_id: Optional[str] = Header(None),
):
    raw_body = await request.body()
    if not verify_webhook_signature(raw_body, x_razorpay_signature or ""):
        raise HTTPException(status_code=400, detail="Invalid Razorpay webhook signature")

    payload = json.loads(raw_body.decode("utf-8"))
    event_type = payload.get("event", "unknown")
    event_id = x_razorpay_event_id or hashlib.sha256(raw_body).hexdigest()

    entity = payload.get("payload", {}).get("payment", {}).get("entity", {})
    refund_entity = payload.get("payload", {}).get("refund", {}).get("entity", {})
    rzp_order_id = entity.get("order_id") or refund_entity.get("order_id")
    rzp_payment_id = entity.get("id") or refund_entity.get("payment_id")

    conn = get_connection()
    try:
        # Idempotency check
        existing = conn.execute(
            "SELECT id FROM payment_webhook_logs WHERE eventId = ?", (event_id,)
        ).fetchone()
        if existing:
            return {"status": "duplicate_ignored", "eventId": event_id}

        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            INSERT INTO payment_webhook_logs
              (eventId, eventType, razorpayOrderId, razorpayPaymentId, signatureVerified, payloadJson, processedAt)
            VALUES (?, ?, ?, ?, 1, ?, ?)
            """,
            (event_id, event_type, rzp_order_id, rzp_payment_id, raw_body.decode("utf-8"), now),
        )

        if event_type == "payment.authorized" and rzp_order_id:
            conn.execute(
                "UPDATE payments SET paymentStatus = 'Authorized', razorpayPaymentId = COALESCE(razorpayPaymentId, ?), updatedAt = ? WHERE razorpayOrderId = ? AND paymentStatus = 'Created'",
                (rzp_payment_id, now, rzp_order_id),
            )
        elif event_type == "payment.captured" and rzp_order_id:
            pmt_row = conn.execute("SELECT * FROM payments WHERE razorpayOrderId = ?", (rzp_order_id,)).fetchone()
            if pmt_row and pmt_row["paymentStatus"] != "Captured":
                pmt = dict(pmt_row)
                order_row = conn.execute("SELECT batchId FROM orders WHERE orderId = ?", (pmt["orderId"],)).fetchone()
                sync_status = _sync_blockchain_purchase(conn, order_row["batchId"]) if order_row else "Pending"
                conn.execute(
                    "UPDATE payments SET paymentStatus = 'Captured', razorpayPaymentId = COALESCE(razorpayPaymentId, ?), paymentMethod = ?, signatureVerified = 1, blockchainSyncStatus = ?, updatedAt = ? WHERE id = ?",
                    (rzp_payment_id, entity.get("method"), sync_status, now, pmt["id"]),
                )
                conn.execute("UPDATE orders SET status = 'Completed', updatedAt = ? WHERE orderId = ?", (now, pmt["orderId"]))
                if order_row:
                    conn.execute("UPDATE batches SET status = 'Purchased', updatedAt = ? WHERE batchId = ?", (now, order_row["batchId"]))
        elif event_type == "payment.failed" and rzp_order_id:
            conn.execute(
                "UPDATE payments SET paymentStatus = 'Failed', razorpayPaymentId = COALESCE(razorpayPaymentId, ?), updatedAt = ? WHERE razorpayOrderId = ? AND paymentStatus IN ('Created', 'Authorized')",
                (rzp_payment_id, now, rzp_order_id),
            )
        elif event_type == "refund.processed" and rzp_payment_id:
            conn.execute(
                "UPDATE payments SET refundStatus = 'Processed', refundId = COALESCE(refundId, ?), paymentStatus = 'Refunded', updatedAt = ? WHERE razorpayPaymentId = ?",
                (refund_entity.get("id"), now, rzp_payment_id),
            )

        conn.commit()
        return {"status": "processed", "eventId": event_id, "eventType": event_type}
    except HTTPException:
        conn.rollback()
        raise
    finally:
        conn.close()


@router.post("/refund")
def refund_payment(
    body: RefundRequest,
    current_user: dict = Depends(require_role("admin")),
):
    conn = get_connection()
    try:
        pmt_row = conn.execute(
            "SELECT * FROM payments WHERE razorpayPaymentId = ?", (body.paymentId,)
        ).fetchone()
        if not pmt_row:
            raise HTTPException(status_code=404, detail=f"Payment '{body.paymentId}' not found")
        pmt = dict(pmt_row)

        if pmt["paymentStatus"] != "Captured":
            raise HTTPException(status_code=409, detail=f"Only captured payments can be refunded (status: {pmt['paymentStatus']})")
        if pmt["refundStatus"] == "Processed":
            raise HTTPException(status_code=409, detail="Refund has already been processed for this payment")

        refund_inr = body.amount if body.amount is not None else pmt["amount"]
        if refund_inr <= 0 or refund_inr > pmt["amount"]:
            raise HTTPException(status_code=422, detail=f"Invalid refund amount ({refund_inr}); must be > 0 and <= {pmt['amount']}")

        refund_paise = int(round(refund_inr * 100))
        rzp_refund = issue_razorpay_refund(
            razorpay_payment_id=body.paymentId,
            amount_paise=refund_paise,
            notes={"reason": body.reason or "Admin refund", "orderId": pmt["orderId"]},
        )

        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            UPDATE payments
               SET refundId = ?, refundAmount = ?, refundStatus = 'Processed',
                   paymentStatus = 'Refunded', updatedAt = ?
             WHERE id = ?
            """,
            (rzp_refund["refundId"], refund_inr, now, pmt["id"]),
        )
        conn.commit()
        return {
            "success": True,
            "paymentId": body.paymentId,
            "orderId": pmt["orderId"],
            "refundId": rzp_refund["refundId"],
            "refundAmount": refund_inr,
            "refundStatus": "Processed",
        }
    except HTTPException:
        conn.rollback()
        raise
    finally:
        conn.close()


@router.post("/{order_id}/cancel")
def cancel_payment_order(
    order_id: str,
    current_user: dict = Depends(require_role("buyer", "admin")),
):
    """Cancel an unpaid/pending payment order before capture."""
    conn = get_connection()
    try:
        order_row = conn.execute("SELECT * FROM orders WHERE orderId = ?", (order_id,)).fetchone()
        if not order_row:
            raise HTTPException(status_code=404, detail=f"Order '{order_id}' not found")
        order = dict(order_row)
        if current_user.get("role") == "buyer" and order["buyerId"] != current_user["id"]:
            raise HTTPException(status_code=403, detail="Access denied: not your order")

        pmt_row = conn.execute(
            "SELECT * FROM payments WHERE orderId = ? ORDER BY id DESC LIMIT 1",
            (order_id,),
        ).fetchone()
        if not pmt_row:
            raise HTTPException(status_code=404, detail=f"Payment record not found for order '{order_id}'")
        pmt = dict(pmt_row)
        if pmt["paymentStatus"] in ("Captured", "Refunded"):
            raise HTTPException(status_code=409, detail=f"Cannot cancel payment in status '{pmt['paymentStatus']}'")

        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            "UPDATE payments SET paymentStatus = 'Cancelled', updatedAt = ? WHERE id = ?",
            (now, pmt["id"]),
        )
        conn.execute(
            "UPDATE orders SET status = 'Cancelled', updatedAt = ? WHERE orderId = ?",
            (now, order_id),
        )
        conn.commit()
        return {
            "orderId": order_id,
            "paymentStatus": "Cancelled",
            "upiStatus": "CANCELLED",
            "orderStatus": "Cancelled",
        }
    finally:
        conn.close()


@router.get("")
def list_payments(current_user: dict = Depends(get_current_user)):
    conn = get_connection()
    try:
        role = current_user.get("role")
        if role == "admin":
            rows = conn.execute("SELECT * FROM payments ORDER BY id DESC").fetchall()
        elif role == "buyer":
            rows = conn.execute("SELECT * FROM payments WHERE buyerId = ? ORDER BY id DESC", (current_user["id"],)).fetchall()
        elif role == "farmer":
            rows = conn.execute("SELECT * FROM payments WHERE farmerId = ? ORDER BY id DESC", (current_user["id"],)).fetchall()
        else:
            raise HTTPException(status_code=403, detail="Access forbidden")
        return {"payments": [_enrich_payment(dict(r)) for r in rows]}
    finally:
        conn.close()


@router.get("/order/{order_id}")
def get_payments_by_order(order_id: str, current_user: dict = Depends(get_current_user)):
    conn = get_connection()
    try:
        role = current_user.get("role")
        if role not in ("admin", "buyer", "farmer"):
            raise HTTPException(status_code=403, detail="Access forbidden")
        rows = conn.execute("SELECT * FROM payments WHERE orderId = ? ORDER BY id DESC", (order_id,)).fetchall()
        if not rows:
            raise HTTPException(status_code=404, detail=f"No payments found for order '{order_id}'")
        payments = [_enrich_payment(dict(r)) for r in rows]
        if role == "buyer" and payments[0]["buyerId"] != current_user["id"]:
            raise HTTPException(status_code=403, detail="Access denied")
        if role == "farmer" and payments[0]["farmerId"] != current_user["id"]:
            raise HTTPException(status_code=403, detail="Access denied")
        return {"orderId": order_id, "payments": payments}
    finally:
        conn.close()


@router.get("/{payment_id}")
def get_payment_detail(payment_id: str, current_user: dict = Depends(get_current_user)):
    conn = get_connection()
    try:
        role = current_user.get("role")
        if role not in ("admin", "buyer", "farmer"):
            raise HTTPException(status_code=403, detail="Access forbidden")
        row = conn.execute(
            "SELECT * FROM payments WHERE razorpayPaymentId = ? OR razorpayOrderId = ? OR CAST(id AS TEXT) = ?",
            (payment_id, payment_id, payment_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Payment '{payment_id}' not found")
        pmt = _enrich_payment(dict(row))
        if role == "buyer" and pmt["buyerId"] != current_user["id"]:
            raise HTTPException(status_code=403, detail="Access denied")
        if role == "farmer" and pmt["farmerId"] != current_user["id"]:
            raise HTTPException(status_code=403, detail="Access denied")
        return pmt
    finally:
        conn.close()
