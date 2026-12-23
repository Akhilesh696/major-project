"""
Reusable Pinata IPFS Service for AgriTrust ML.
- Image validation (type, size, PIL integrity) + SHA-256 hashing
- Pinata v1 multipart upload with retry & timeout handling
- Gateway retrieval with fallback gateways & SHA-256 integrity verification
- Never generates fake CIDs when SIMULATE_IPFS=false
"""
import io
import os
import json
import time
import hashlib
import logging
from typing import Optional, Dict, Any

import requests
from PIL import Image
from fastapi import HTTPException, status

logger = logging.getLogger(__name__)

ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp", "image/jpg"}
MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10 MB

PINATA_PIN_URL = "https://api.pinata.cloud/pinning/pinFileToIPFS"
PINATA_AUTH_URL = "https://api.pinata.cloud/data/testAuthentication"

DEFAULT_GATEWAY = "https://gateway.pinata.cloud/ipfs"
FALLBACK_GATEWAYS = [
    "https://ipfs.io/ipfs",
    "https://dweb.link/ipfs",
]


def get_configured_gateway() -> str:
    return (os.getenv("PINATA_GATEWAY") or DEFAULT_GATEWAY).strip().rstrip("/")


def is_simulate_ipfs() -> bool:
    return os.getenv("SIMULATE_IPFS", "false").strip().lower() == "true"


def compute_sha256(contents: bytes) -> str:
    return hashlib.sha256(contents).hexdigest()


def validate_image_bytes(contents: bytes, content_type: str = "image/jpeg"):
    if (content_type or "").lower() not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid image type '{content_type}'. Allowed: JPEG, PNG, WEBP.",
        )
    if not contents or len(contents) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    if len(contents) > MAX_IMAGE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File exceeds maximum size limit of 10 MB (received {len(contents)} bytes).",
        )
    try:
        with Image.open(io.BytesIO(contents)) as img:
            img.verify()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid or corrupted image file: {exc}",
        )


def test_pinata_authentication() -> Dict[str, Any]:
    """Verify Pinata JWT against Pinata testAuthentication endpoint."""
    pinata_jwt = os.getenv("PINATA_JWT", "").strip()
    if not pinata_jwt:
        return {"authenticated": False, "reason": "PINATA_JWT is not configured"}

    try:
        resp = requests.get(
            PINATA_AUTH_URL,
            headers={"Authorization": f"Bearer {pinata_jwt}"},
            timeout=10,
        )
        if resp.status_code == 200:
            return {"authenticated": True, "message": resp.json().get("message", "OK")}
        return {"authenticated": False, "statusCode": resp.status_code, "reason": resp.text[:200]}
    except requests.exceptions.RequestException as exc:
        return {"authenticated": False, "reason": str(exc)}


def pin_file_to_pinata(
    contents: bytes,
    filename: str = "crop_image.jpg",
    content_type: str = "image/jpeg",
    batch_id: Optional[str] = None,
    max_retries: int = 2,
) -> Dict[str, Any]:
    """
    Validate image, compute SHA-256, and pin file bytes to Pinata IPFS.
    Retries transient network/5xx errors. Never generates fake CIDs.
    """
    validate_image_bytes(contents, content_type)
    sha256_hash = compute_sha256(contents)

    if is_simulate_ipfs():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SIMULATE_IPFS is enabled; genuine Pinata upload is required.",
        )

    pinata_jwt = os.getenv("PINATA_JWT", "").strip()
    if not pinata_jwt:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Pinata credentials not configured. PINATA_JWT environment variable is missing on server.",
        )

    keyvalues = {"sha256": sha256_hash}
    if batch_id:
        keyvalues["batchId"] = batch_id

    metadata = json.dumps({"name": filename, "keyvalues": keyvalues})
    headers = {"Authorization": f"Bearer {pinata_jwt}"}

    last_exc = None
    for attempt in range(max_retries + 1):
        try:
            response = requests.post(
                PINATA_PIN_URL,
                files={"file": (filename, contents, content_type)},
                data={"pinataMetadata": metadata},
                headers=headers,
                timeout=30,
            )
            if response.status_code == 200:
                resp_json = response.json()
                ipfs_hash = resp_json.get("IpfsHash")
                if not ipfs_hash:
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail="Pinata response missing IpfsHash field.",
                    )
                gateway = get_configured_gateway()
                return {
                    "ipfsHash": ipfs_hash,
                    "IpfsHash": ipfs_hash,
                    "url": f"{gateway}/{ipfs_hash}",
                    "gatewayUrl": f"{gateway}/{ipfs_hash}",
                    "sha256Hash": sha256_hash,
                    "originalFilename": filename,
                    "fileSize": len(contents),
                    "pinSize": resp_json.get("PinSize"),
                    "timestamp": resp_json.get("Timestamp"),
                    "uploadStatus": "verified",
                    "storageMode": "pinata",
                }

            # Retry on 5xx / 429; fail immediately on 4xx auth/validation errors
            if response.status_code >= 500 or response.status_code == 429:
                last_exc = f"Pinata HTTP {response.status_code}: {response.text[:200]}"
                if attempt < max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Pinata IPFS pinning rejected ({response.status_code}): {response.text[:200]}",
            )
        except requests.exceptions.Timeout:
            last_exc = "Timeout communicating with Pinata IPFS service."
            if attempt < max_retries:
                time.sleep(0.5 * (attempt + 1))
                continue
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail=last_exc,
            )
        except requests.exceptions.RequestException as exc:
            last_exc = f"Network error communicating with Pinata: {exc}"
            if attempt < max_retries:
                time.sleep(0.5 * (attempt + 1))
                continue
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=last_exc,
            )

    raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=last_exc or "Pinata upload failed.")


def fetch_from_ipfs(cid: str, expected_sha256: Optional[str] = None) -> Dict[str, Any]:
    """
    Retrieve content by CID from configured Pinata gateway with fallback gateways.
    Verifies SHA-256 integrity if expected_sha256 is provided.
    """
    cid_clean = (cid or "").strip()
    if not cid_clean or "/" in cid_clean or ".." in cid_clean:
        raise HTTPException(status_code=400, detail="Invalid IPFS CID")

    gateways = [get_configured_gateway()] + [
        g for g in FALLBACK_GATEWAYS if g != get_configured_gateway()
    ]

    errors = []
    for gw in gateways:
        url = f"{gw}/{cid_clean}"
        try:
            resp = requests.get(url, timeout=15)
            if resp.status_code == 200 and resp.content:
                actual_sha = compute_sha256(resp.content)
                integrity_ok = (actual_sha == expected_sha256) if expected_sha256 else None
                if expected_sha256 and not integrity_ok:
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail="Retrieved IPFS content failed SHA-256 integrity verification.",
                    )
                return {
                    "cid": cid_clean,
                    "content": resp.content,
                    "contentType": resp.headers.get("Content-Type", "application/octet-stream"),
                    "gatewayUsed": gw,
                    "gatewayUrl": url,
                    "sha256Hash": actual_sha,
                    "integrityVerified": integrity_ok,
                }
            errors.append(f"{gw}: HTTP {resp.status_code}")
        except HTTPException:
            raise
        except requests.exceptions.RequestException as exc:
            errors.append(f"{gw}: {exc}")

    raise HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail=f"Failed to retrieve CID '{cid_clean}' from all gateways: {'; '.join(errors)}",
    )


def get_ipfs_status(verify_auth: bool = False) -> Dict[str, Any]:
    pinata_jwt = os.getenv("PINATA_JWT", "").strip()
    auth_info = test_pinata_authentication() if (verify_auth and pinata_jwt) else None
    return {
        "configured": bool(pinata_jwt),
        "simulateIpfs": is_simulate_ipfs(),
        "gateway": get_configured_gateway(),
        "fallbackGateways": FALLBACK_GATEWAYS,
        "mode": "simulation_disabled" if not is_simulate_ipfs() else "simulated",
        "authCheck": auth_info,
    }
