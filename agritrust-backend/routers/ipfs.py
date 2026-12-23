"""
IPFS router — /api/ipfs
- POST /api/ipfs/upload           : Authenticated Pinata upload + SHA-256 + DB persistence
- GET  /api/ipfs/status           : Pinata configuration & gateway status (no secrets exposed)
- GET  /api/ipfs/verify/{batch_id}: Verify batch IPFS CID & SHA-256 metadata
- GET  /api/ipfs/{cid}            : Retrieve image via configured/fallback gateway + SHA-256 check
"""
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Query, Depends, Response, status

from database import get_connection
from routers.auth import get_current_user
from services.ipfs import (
    pin_file_to_pinata,
    fetch_from_ipfs,
    get_ipfs_status,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/ipfs", tags=["ipfs"])


def record_ipfs_upload(
    ipfs_cid: str,
    sha256_hash: str,
    original_filename: str,
    content_type: str,
    file_size: int,
    gateway_url: str,
    batch_id: Optional[str] = None,
    upload_status: str = "verified",
    storage_mode: str = "pinata",
) -> str:
    """Persist IPFS upload metadata to SQLite ipfs_uploads table."""
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO ipfs_uploads
              (batchId, ipfsCid, originalFilename, sha256Hash, contentType,
               fileSize, gatewayUrl, uploadStatus, storageMode, uploadTimestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                batch_id,
                ipfs_cid,
                original_filename,
                sha256_hash,
                content_type,
                file_size,
                gateway_url,
                upload_status,
                storage_mode,
                now,
            ),
        )
        conn.commit()
        return now
    finally:
        conn.close()


@router.get("/status")
def ipfs_status(verifyAuth: bool = Query(False)):
    """Return IPFS/Pinata configuration and gateway status without exposing secrets."""
    return get_ipfs_status(verify_auth=verifyAuth)


@router.get("/verify/{batch_id}")
def verify_batch_ipfs(batch_id: str, fetchCheck: bool = Query(False)):
    """Verify IPFS CID & SHA-256 metadata associated with a batch."""
    conn = get_connection()
    try:
        batch_row = conn.execute(
            "SELECT batchId, ipfsHash FROM batches WHERE batchId = ?",
            (batch_id,),
        ).fetchone()
        if not batch_row:
            raise HTTPException(status_code=404, detail=f"Batch '{batch_id}' not found")

        upload_row = conn.execute(
            "SELECT * FROM ipfs_uploads WHERE batchId = ? ORDER BY id DESC LIMIT 1",
            (batch_id,),
        ).fetchone()
    finally:
        conn.close()

    cid = batch_row["ipfsHash"] or (upload_row["ipfsCid"] if upload_row else None)
    if not cid:
        return {
            "verified": False,
            "batchId": batch_id,
            "ipfsCid": None,
            "uploadStatus": "pending",
            "message": "No IPFS CID recorded for this batch",
        }

    expected_sha = upload_row["sha256Hash"] if upload_row else None
    gateway_verified = None
    if fetchCheck:
        fetched = fetch_from_ipfs(cid, expected_sha256=expected_sha)
        gateway_verified = fetched.get("integrityVerified", True)

    return {
        "verified": True,
        "batchId": batch_id,
        "ipfsCid": cid,
        "sha256Hash": expected_sha,
        "originalFilename": upload_row["originalFilename"] if upload_row else None,
        "gatewayUrl": upload_row["gatewayUrl"] if upload_row else f"https://ipfs.io/ipfs/{cid}",
        "uploadStatus": upload_row["uploadStatus"] if upload_row else "verified",
        "storageMode": upload_row["storageMode"] if upload_row else "pinata",
        "uploadTimestamp": upload_row["uploadTimestamp"] if upload_row else None,
        "gatewayIntegrityChecked": fetchCheck,
        "gatewayIntegrityVerified": gateway_verified,
    }


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    batchId: Optional[str] = Form(None),
    current_user: dict = Depends(get_current_user),
):
    """
    Upload an image file to Pinata IPFS.
    Requires authentication. If batchId is provided, verifies ownership/admin and updates batch.
    """
    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No file provided.")

    if batchId:
        conn = get_connection()
        try:
            row = conn.execute("SELECT userId FROM batches WHERE batchId = ?", (batchId,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail=f"Batch '{batchId}' not found")
            if current_user.get("role") != "admin" and row["userId"] != current_user.get("id"):
                raise HTTPException(status_code=403, detail="Not authorized to attach IPFS file to this batch")
        finally:
            conn.close()

    contents = await file.read()
    content_type = file.content_type or "image/jpeg"
    filename = file.filename or "crop_image.jpg"

    result = pin_file_to_pinata(
        contents=contents,
        filename=filename,
        content_type=content_type,
        batch_id=batchId,
    )

    upload_ts = record_ipfs_upload(
        ipfs_cid=result["ipfsHash"],
        sha256_hash=result["sha256Hash"],
        original_filename=filename,
        content_type=content_type,
        file_size=result["fileSize"],
        gateway_url=result["gatewayUrl"],
        batch_id=batchId,
        upload_status=result["uploadStatus"],
        storage_mode=result["storageMode"],
    )

    if batchId:
        conn = get_connection()
        try:
            conn.execute(
                "UPDATE batches SET ipfsHash = ?, updatedAt = ? WHERE batchId = ?",
                (result["ipfsHash"], upload_ts, batchId),
            )
            conn.commit()
        finally:
            conn.close()

    result["batchId"] = batchId
    result["uploadTimestamp"] = upload_ts
    logger.info("Pinned '%s' to IPFS: %s by %s", filename, result["ipfsHash"], current_user.get("email"))
    return result


@router.get("/{cid}")
def retrieve_by_cid(cid: str):
    """
    Retrieve image from configured IPFS gateway (with fallback gateways)
    and verify SHA-256 integrity if recorded in ipfs_uploads.
    """
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT sha256Hash, contentType FROM ipfs_uploads WHERE ipfsCid = ? ORDER BY id DESC LIMIT 1",
            (cid,),
        ).fetchone()
    finally:
        conn.close()

    expected_sha = row["sha256Hash"] if row else None
    fetched = fetch_from_ipfs(cid, expected_sha256=expected_sha)
    media_type = (row["contentType"] if row and row["contentType"] else None) or fetched["contentType"]

    return Response(
        content=fetched["content"],
        media_type=media_type,
        headers={
            "X-IPFS-CID": cid,
            "X-SHA256-Hash": fetched["sha256Hash"],
            "X-SHA256-Verified": str(fetched["integrityVerified"]) if expected_sha else "untracked",
            "X-IPFS-Gateway": fetched["gatewayUsed"],
        },
    )
