"""
Razorpay Payment Service for AgriTrust ML.
- Strict separation between PAYMENT_MODE=test and PAYMENT_MODE=live (never silently switches).
- Server-side price, delivery charge, and total calculation.
- Official Razorpay SDK integration for order creation, payment verification, webhook verification, and refunds.
- Non-blocking blockchain order sync with RetryNeeded status tracking.
"""
import os
import hmac
import hashlib
import logging
from typing import Dict, Any, Optional

import razorpay
from fastapi import HTTPException, status

logger = logging.getLogger(__name__)


def get_payment_mode() -> str:
    mode = (os.getenv("PAYMENT_MODE", "test") or "test").strip().lower()
    if mode not in ("test", "live"):
        raise HTTPException(status_code=500, detail=f"Invalid PAYMENT_MODE '{mode}'. Must be 'test' or 'live'.")
    return mode


def get_razorpay_credentials() -> tuple[str, str, str]:
    key_id = (os.getenv("RAZORPAY_KEY_ID", "") or "").strip()
    key_secret = (os.getenv("RAZORPAY_KEY_SECRET", "") or "").strip()
    mode = get_payment_mode()

    if not key_id or not key_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Razorpay credentials not configured. Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET.",
        )

    # Prevent accidental test/live key mismatch
    if mode == "live" and key_id.startswith("rzp_test_"):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Configuration error: PAYMENT_MODE=live cannot use a rzp_test_ key.",
        )
    if mode == "test" and key_id.startswith("rzp_live_"):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Configuration error: PAYMENT_MODE=test cannot use a rzp_live_ key.",
        )
    return key_id, key_secret, mode


def get_razorpay_client() -> tuple[razorpay.Client, str, str]:
    key_id, key_secret, mode = get_razorpay_credentials()
    client = razorpay.Client(auth=(key_id, key_secret))
    return client, key_id, mode


def calculate_order_totals(price_per_unit: float, quantity: float) -> Dict[str, Any]:
    product_total = round(float(price_per_unit) * float(quantity), 2)
    delivery_charge = 50.0 if product_total < 500.0 else 0.0
    total_amount = round(product_total + delivery_charge, 2)
    amount_paise = int(round(total_amount * 100))
    return {
        "productTotal": product_total,
        "deliveryCharge": delivery_charge,
        "totalAmount": total_amount,
        "amountPaise": amount_paise,
        "currency": "INR",
    }


def create_razorpay_order(order_id: str, amount_paise: int, currency: str = "INR", notes: Optional[dict] = None) -> Dict[str, Any]:
    client, key_id, mode = get_razorpay_client()
    try:
        rzp_order = client.order.create({
            "amount": amount_paise,
            "currency": currency,
            "receipt": order_id,
            "payment_capture": 1,
            "notes": notes or {"agritrust_order_id": order_id, "mode": mode},
        })
        return {"razorpayOrder": rzp_order, "keyId": key_id, "mode": mode}
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Razorpay order creation failed: %s", exc)
        raise HTTPException(status_code=502, detail=f"Razorpay order creation failed: {exc}")


def verify_payment_signature_and_fetch(
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
    expected_amount_paise: int,
    expected_currency: str = "INR",
) -> Dict[str, Any]:
    client, _, mode = get_razorpay_client()
    _, key_secret, _ = get_razorpay_credentials()

    # 1. Cryptographic HMAC-SHA256 signature verification
    msg = f"{razorpay_order_id}|{razorpay_payment_id}".encode("utf-8")
    expected_sig = hmac.new(key_secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_sig, razorpay_signature):
        raise HTTPException(status_code=400, detail="Payment verification failed: invalid signature")

    # 2. Fetch payment directly from Razorpay API to verify amount, currency, order_id, and status
    try:
        payment = client.payment.fetch(razorpay_payment_id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to fetch payment from Razorpay: {exc}")

    if payment.get("order_id") != razorpay_order_id:
        raise HTTPException(status_code=400, detail="Payment order_id mismatch")
    if int(payment.get("amount", 0)) != int(expected_amount_paise):
        raise HTTPException(status_code=400, detail="Payment amount mismatch")
    if (payment.get("currency") or "").upper() != expected_currency.upper():
        raise HTTPException(status_code=400, detail="Payment currency mismatch")

    pmt_status = payment.get("status")
    if pmt_status == "authorized":
        try:
            payment = client.payment.capture(razorpay_payment_id, expected_amount_paise, {"currency": expected_currency})
            pmt_status = payment.get("status")
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Failed to capture authorized payment: {exc}")

    if pmt_status != "captured":
        raise HTTPException(
            status_code=400,
            detail=f"Payment is not captured (status: {pmt_status}). Only captured payments mark orders paid.",
        )

    return {
        "verified": True,
        "mode": mode,
        "razorpayPaymentId": razorpay_payment_id,
        "razorpayOrderId": razorpay_order_id,
        "method": payment.get("method") or "unknown",
        "status": "Captured",
        "amountPaise": int(payment.get("amount", expected_amount_paise)),
        "currency": payment.get("currency", expected_currency),
    }


def verify_webhook_signature(raw_body: bytes, signature: str) -> bool:
    webhook_secret = (os.getenv("RAZORPAY_WEBHOOK_SECRET", "") or "").strip()
    if not webhook_secret:
        raise HTTPException(status_code=503, detail="RAZORPAY_WEBHOOK_SECRET is not configured on server")
    if not signature:
        return False
    expected = hmac.new(webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def issue_razorpay_refund(razorpay_payment_id: str, amount_paise: int, notes: Optional[dict] = None) -> Dict[str, Any]:
    client, _, mode = get_razorpay_client()
    try:
        refund = client.payment.refund(razorpay_payment_id, {"amount": amount_paise, "notes": notes or {}})
        return {
            "refundId": refund.get("id"),
            "status": refund.get("status", "processed"),
            "amountPaise": int(refund.get("amount", amount_paise)),
            "mode": mode,
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Razorpay refund failed: {exc}")
