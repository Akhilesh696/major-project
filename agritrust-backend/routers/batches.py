import os
import uuid
import io
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Query, Depends, status
from PIL import Image

from database import get_connection
from routers.auth import get_current_user, require_role

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/batches", tags=["batches"])

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "uploads")
ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp", "image/jpg"}
MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10 MB


def row_to_dict(row) -> dict:
    return dict(row) if row else None


def generate_batch_id(crop_type: str) -> str:
    """Generate unique batch ID like TOM-2026-001 (collision-safe even after deletions)."""
    prefix = crop_type[:3].upper()
    year = datetime.now().year
    base = f"{prefix}-{year}-"
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT batchId FROM batches WHERE batchId LIKE ?", (f"{base}%",)
        ).fetchall()
    finally:
        conn.close()
    max_seq = 0
    for r in rows:
        suffix = r["batchId"][len(base):]
        if suffix.isdigit():
            max_seq = max(max_seq, int(suffix))
    return f"{base}{str(max_seq + 1).zfill(3)}"


@router.post("", status_code=201)
async def create_batch(
    cropType: str = Form(...),
    quantity: float = Form(...),
    unit: str = Form("kg"),
    harvestDate: str = Form(...),
    location: str = Form(...),
    image: Optional[UploadFile] = File(None),
    current_user: dict = Depends(require_role('farmer')),
):
    """
    Create a new batch. Requires farmer authentication.
    User identity derived from JWT token, not from form data.
    """
    if quantity <= 0:
        raise HTTPException(status_code=400, detail="Quantity must be greater than zero.")
    if not cropType or not cropType.strip():
        raise HTTPException(status_code=400, detail="cropType is required.")

    # Validate and save image
    image_url = None
    image_contents = None
    if image and image.filename:
        if image.content_type not in ALLOWED_TYPES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid image type. Allowed: JPEG, PNG, WEBP",
            )
        contents = await image.read()
        if len(contents) > MAX_IMAGE_SIZE:
            raise HTTPException(status_code=400, detail="Image too large. Max 10MB.")

        os.makedirs(UPLOAD_DIR, exist_ok=True)
        ext = os.path.splitext(image.filename)[1] or ".jpg"
        filename = f"{uuid.uuid4().hex}{ext}"
        filepath = os.path.join(UPLOAD_DIR, filename)
        with open(filepath, "wb") as f:
            f.write(contents)
        image_url = f"/uploads/{filename}"
        # Keep image contents for ML analysis
        image_contents = contents

    batch_id = generate_batch_id(cropType)
    now = datetime.utcnow().isoformat()

    # ML Analysis: if image provided, run inference and get grade/confidence/price
    grade = None
    confidence = None
    predicted_price = None
    
    if image_contents:
        try:
            from routers.ml import _run_model
            ml_result = _run_model(image_contents, cropType, batch_id=batch_id)
            grade = ml_result.get("grade")
            confidence = ml_result.get("confidence")
            predicted_price = ml_result.get("predictedPrice")
            logger.info(f"ML analysis completed for {batch_id}: Grade={grade}, Confidence={confidence}%, Price={predicted_price}")
        except Exception as ml_err:
            # Log but don't fail batch creation if ML fails or crop is pending training
            logger.warning(f"ML analysis skipped/failed for {batch_id}: {ml_err}")

    # IPFS Upload: if image provided, upload to Pinata IPFS and record genuine CID + SHA-256
    ipfs_hash = None
    ipfs_sha256 = None
    if image_contents:
        try:
            from services.ipfs import pin_file_to_pinata
            from routers.ipfs import record_ipfs_upload
            ipfs_result = pin_file_to_pinata(
                image_contents,
                filename=image.filename or f"{batch_id}.jpg",
                content_type=image.content_type or "image/jpeg",
                batch_id=batch_id,
            )
            ipfs_hash = ipfs_result.get("ipfsHash")
            ipfs_sha256 = ipfs_result.get("sha256Hash")
            record_ipfs_upload(
                ipfs_cid=ipfs_hash,
                sha256_hash=ipfs_sha256,
                original_filename=image.filename or f"{batch_id}.jpg",
                content_type=image.content_type or "image/jpeg",
                file_size=ipfs_result.get("fileSize", len(image_contents)),
                gateway_url=ipfs_result.get("gatewayUrl", f"https://ipfs.io/ipfs/{ipfs_hash}"),
                batch_id=batch_id,
            )
            logger.info(f"IPFS upload completed for {batch_id}: CID={ipfs_hash}")
        except Exception as ipfs_err:
            # Preserve batch creation if Pinata credentials are missing or upload fails
            # Never generate a fake CID; leave as None and log that IPFS storage is incomplete
            logger.warning(f"IPFS upload incomplete for {batch_id}: {ipfs_err}")

    # Derive farmer info from authenticated user (never trust frontend)
    farmer_name = current_user.get("name")
    farmer_email = current_user.get("email")
    user_id = current_user.get("id")

    # Blockchain Registration: register batch on smart contract via Web3.py
    blockchain_tx_hash = None
    try:
        from services.blockchain import register_batch_on_chain
        from routers.blockchain import record_confirmed_tx
        chain_res = register_batch_on_chain(
            batch_id=batch_id,
            crop_type=cropType,
            ipfs_cid=ipfs_hash,
            quality_grade=grade,
            farmer_address=None,
        )
        if chain_res.get("success"):
            blockchain_tx_hash = chain_res.get("txHash")
            record_confirmed_tx(
                batch_id=batch_id,
                tx_hash=blockchain_tx_hash,
                contract_address=chain_res.get("contractAddress") or "",
                network_id=chain_res.get("chainId"),
                block_number=chain_res.get("blockNumber"),
                action="registerBatch",
                ipfs_cid=chain_res.get("ipfsCid"),
            )
            logger.info(f"Blockchain registration completed for {batch_id}: Tx={blockchain_tx_hash}")
        else:
            logger.warning(f"Blockchain registration skipped/failed for {batch_id}: {chain_res.get('error')}")
    except Exception as bc_err:
        logger.warning(f"Blockchain registration error for {batch_id}: {bc_err}")

    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO batches
              (batchId, cropType, quantity, unit, harvestDate, location,
               farmerName, farmerEmail, userId, imageUrl, grade, confidence, predictedPrice,
               ipfsHash, blockchainTxHash, qrCodeUrl, status, createdAt)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                batch_id, cropType, quantity, unit, harvestDate, location,
                farmer_name, farmer_email, user_id, image_url, grade, confidence, predicted_price,
                ipfs_hash, blockchain_tx_hash, f"/verify/{batch_id}", "Processing", now,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM batches WHERE batchId = ?", (batch_id,)
        ).fetchone()
        logger.info(f"Batch {batch_id} created by user {user_id} ({farmer_email}) with tx {blockchain_tx_hash}")
        return row_to_dict(row)
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        conn.close()


@router.get("")
def get_batches(
    status: Optional[str] = Query(None),
    cropType: Optional[str] = Query(None),
    grade: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=200),
    skip: int = Query(0, ge=0),
    current_user: dict = Depends(get_current_user),
):
    """
    Get batches for the current authenticated user.
    - Farmers see only their own batches.
    - Buyers / inspectors / admins see all Available + Processing + Purchased batches.
    Supports: status, cropType, grade, search (text), page/limit pagination.
    """
    conn = get_connection()
    base = "FROM batches WHERE 1=1"
    params: list = []

    # Role-based filtering
    role = current_user.get("role")
    if role == "farmer":
        base += " AND userId = ?"
        params.append(current_user.get("id"))

    if status:
        base += " AND status = ?"
        params.append(status)
    if cropType:
        base += " AND cropType LIKE ?"
        params.append(f"%{cropType}%")
    if grade:
        base += " AND grade = ?"
        params.append(grade)
    if search:
        base += " AND (cropType LIKE ? OR location LIKE ? OR farmerName LIKE ? OR batchId LIKE ?)"
        term = f"%{search}%"
        params.extend([term, term, term, term])

    # Total count
    total = conn.execute(f"SELECT COUNT(*) {base}", params).fetchone()[0]

    # Pagination: support both page+limit and skip+limit
    offset = (page - 1) * limit if skip == 0 else skip
    rows = conn.execute(
        f"SELECT * {base} ORDER BY createdAt DESC LIMIT ? OFFSET ?",
        params + [limit, offset]
    ).fetchall()
    conn.close()

    batches = [row_to_dict(r) for r in rows]
    return {
        "batches": batches,
        "total":   total,
        "page":    page,
        "pages":   max(1, (total + limit - 1) // limit),
        "limit":   limit,
    }


@router.get("/{batch_id}")
def get_batch(batch_id: str):
    """
    Get a single batch by ID.
    Public endpoint - no authentication required (for QR code verification).
    """
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM batches WHERE batchId = ?", (batch_id,)
    ).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail=f"Batch '{batch_id}' not found")
    return row_to_dict(row)


@router.get("/{batch_id}/traceability")
def get_traceability(batch_id: str):
    """
    Get traceability information for a batch.
    Public endpoint - no authentication required (for QR code verification).
    Reflects genuine lifecycle events based on batch status, orders, and blockchain confirmation.
    """
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM batches WHERE batchId = ?", (batch_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Batch '{batch_id}' not found")

        batch = row_to_dict(row)
        batch_status = batch.get("status", "Processing")
        created_at = batch.get("createdAt")
        updated_at = batch.get("updatedAt") or created_at
        tx_hash = batch.get("blockchainTxHash")
        tx_snippet = f" (Tx: {tx_hash[:10]}...)" if tx_hash else ""

        # Check if an order exists for this batch
        order_row = conn.execute(
            "SELECT * FROM orders WHERE batchId = ? ORDER BY createdAt DESC LIMIT 1",
            (batch_id,),
        ).fetchone()
        order = row_to_dict(order_row) if order_row else None

        # Stage 1: Farmer Registration
        farmer_details = (
            f"Batch registered on blockchain{tx_snippet}"
            if tx_hash
            else "Batch created by farmer (blockchain registration pending)"
        )
        stages = [
            {
                "stage": "Farmer",
                "actor": batch.get("farmerName") or "Farmer",
                "location": batch.get("location") or "Farm",
                "timestamp": created_at,
                "status": "Completed",
                "details": farmer_details,
                "txHash": tx_hash,
            },
            # Stage 2: Quality Check (ML Grading)
            {
                "stage": "Quality Check",
                "actor": "AgriTrust ML Engine",
                "location": batch.get("location") or "Farm",
                "timestamp": created_at if batch.get("grade") else None,
                "status": "Completed" if batch.get("grade") else "Pending",
                "details": (
                    f"Grade {batch.get('grade')} ({batch.get('confidence')}% confidence)"
                    if batch.get("grade")
                    else "Quality grading pending"
                ),
            },
        ]

        # Stage 3: Transport
        if batch_status in ("InTransit", "Delivered", "Purchased"):
            stages.append(
                {
                    "stage": "Transport",
                    "actor": "AgriTrust Logistics",
                    "location": batch.get("location") or "Transit",
                    "timestamp": updated_at,
                    "status": "In Transit" if batch_status == "InTransit" else "Completed",
                    "details": "Dispatched from farm" if batch_status == "InTransit" else "Transport completed",
                    "origin": batch.get("location") or "Farm",
                    "destination": "Central Distribution Hub",
                }
            )
        else:
            stages.append(
                {
                    "stage": "Transport",
                    "actor": "Pending",
                    "location": batch.get("location") or "Farm",
                    "timestamp": None,
                    "status": "Pending",
                    "details": "Awaiting dispatch from farm",
                    "origin": batch.get("location") or "Farm",
                    "destination": "Central Distribution Hub",
                }
            )

        # Stage 4: Distribution Hub
        if batch_status in ("Delivered", "Purchased"):
            stages.append(
                {
                    "stage": "Distribution Hub",
                    "actor": "AgriTrust Distribution Hub",
                    "location": "Central Distribution Hub",
                    "timestamp": updated_at,
                    "status": "Completed",
                    "details": "Verified arrival at distribution hub",
                }
            )
        else:
            stages.append(
                {
                    "stage": "Distribution Hub",
                    "actor": "Pending",
                    "location": "Central Distribution Hub",
                    "timestamp": None,
                    "status": "Pending",
                    "details": "Awaiting arrival at distribution hub",
                }
            )

        # Stage 5: Buyer & Settlement
        if order:
            buyer_status = "Completed" if (order.get("status") == "Paid" or batch_status == "Purchased") else "Processing"
            stages.append(
                {
                    "stage": "Buyer",
                    "actor": order.get("buyerEmail") or "Verified Buyer",
                    "location": "Destination Marketplace",
                    "timestamp": order.get("createdAt") or updated_at,
                    "status": buyer_status,
                    "details": f"Order #{order.get('orderId')} placed ({order.get('quantity')} {order.get('unit', 'kg')})",
                }
            )
        elif batch_status == "Purchased":
            stages.append(
                {
                    "stage": "Buyer",
                    "actor": "Verified Buyer",
                    "location": "Destination Marketplace",
                    "timestamp": updated_at,
                    "status": "Completed",
                    "details": "Batch purchased and ownership transferred",
                }
            )
        else:
            stages.append(
                {
                    "stage": "Buyer",
                    "actor": "Pending",
                    "location": "Marketplace",
                    "timestamp": None,
                    "status": "Pending",
                    "details": "Listed and available for buyer purchase",
                }
            )

        return stages
    finally:
        conn.close()


@router.delete("/{batch_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_batch(
    batch_id: str,
    current_user: dict = Depends(get_current_user),
):
    """
    Delete a batch. Only the owning farmer can delete their batch.
    """
    conn = get_connection()
    try:
        # Check if batch exists and get owner
        row = conn.execute(
            "SELECT userId FROM batches WHERE batchId = ?", (batch_id,)
        ).fetchone()
        
        if not row:
            raise HTTPException(status_code=404, detail=f"Batch '{batch_id}' not found")
        
        batch_user_id = row["userId"]
        
        # Check ownership
        if batch_user_id != current_user.get("id"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only delete your own batches"
            )
        
        # Delete batch
        conn.execute("DELETE FROM batches WHERE batchId = ?", (batch_id,))
        conn.commit()
        logger.info(f"Batch {batch_id} deleted by user {current_user.get('id')}")
        
    finally:
        conn.close()


VALID_BATCH_STATUSES = {
    "Processing",
    "Available",
    "InTransit",
    "Delivered",
    "Purchased",
    "Cancelled",
    "Rejected",
}


@router.put("/{batch_id}/status")
def update_batch_status(
    batch_id: str,
    new_status: str = Form(...),
    current_user: dict = Depends(get_current_user),
):
    """
    Update batch status. Allowed for owning farmer, inspector, or admin.
    """
    if new_status not in VALID_BATCH_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid batch status '{new_status}'. Allowed: {', '.join(sorted(VALID_BATCH_STATUSES))}",
        )

    conn = get_connection()
    try:
        # Check if batch exists and get owner
        row = conn.execute(
            "SELECT userId FROM batches WHERE batchId = ?", (batch_id,)
        ).fetchone()
        
        if not row:
            raise HTTPException(status_code=404, detail=f"Batch '{batch_id}' not found")
        
        batch_user_id = row["userId"]
        user_role = current_user.get("role")
        
        # Check ownership or admin/inspector role
        if batch_user_id != current_user.get("id") and user_role not in ("admin", "inspector"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only update your own batches"
            )
        
        # Update on-chain status if smart contract is available
        now = datetime.now(timezone.utc).isoformat()
        try:
            from services.blockchain import update_batch_status_on_chain
            chain_res = update_batch_status_on_chain(batch_id, new_status)
            if chain_res.get("success"):
                new_tx = chain_res.get("txHash")
                conn.execute(
                    "UPDATE batches SET status = ?, updatedAt = ?, blockchainTxHash = ? WHERE batchId = ?",
                    (new_status, now, new_tx, batch_id),
                )
                logger.info(f"On-chain status updated for {batch_id}: Tx={new_tx}")
            else:
                conn.execute(
                    "UPDATE batches SET status = ?, updatedAt = ? WHERE batchId = ?",
                    (new_status, now, batch_id),
                )
        except Exception as bc_err:
            logger.warning(f"On-chain status update skipped/failed: {bc_err}")
            conn.execute(
                "UPDATE batches SET status = ?, updatedAt = ? WHERE batchId = ?",
                (new_status, now, batch_id),
            )
        conn.commit()
        
        # Fetch updated batch
        updated_row = conn.execute(
            "SELECT * FROM batches WHERE batchId = ?", (batch_id,)
        ).fetchone()
        
        logger.info(f"Batch {batch_id} status updated to {new_status} by user {current_user.get('id')}")
        return row_to_dict(updated_row)
        
    finally:
        conn.close()
