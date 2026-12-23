"""
Blockchain Router for AgriTrust API (/api/blockchain).
Exposes endpoints for on-chain batch registration, verification, transaction inspection,
and network status monitoring.
"""
import logging
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel

from routers.auth import get_current_user
from services.blockchain import (
    register_batch_on_chain,
    get_batch_from_chain,
    get_blockchain_info,
    get_transaction_details,
)
from database import get_connection

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/blockchain", tags=["blockchain"])


class BlockchainStoreRequest(BaseModel):
    batchId: str
    cropType: Optional[str] = None
    ipfsHash: Optional[str] = None
    grade: Optional[str] = None
    farmerAddress: Optional[str] = None


def record_confirmed_tx(
    batch_id: str,
    tx_hash: str,
    contract_address: str,
    network_id: Optional[int],
    block_number: Optional[int],
    action: str = "registerBatch",
    ipfs_cid: Optional[str] = None,
):
    """Persist only receipt-confirmed transactions to blockchain_transactions."""
    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT OR IGNORE INTO blockchain_transactions
              (batchId, txHash, contractAddress, networkId, blockNumber, txStatus, action, ipfsCid, registeredAt)
            VALUES (?, ?, ?, ?, ?, 'Confirmed', ?, ?, ?)
            """,
            (batch_id, tx_hash, contract_address, network_id, block_number, action, ipfs_cid, now),
        )
        conn.commit()
    finally:
        conn.close()


@router.get("/info")
def get_network_info():
    """Returns local node connectivity, contract address, and latest block."""
    return get_blockchain_info()


@router.get("/status")
def get_network_status():
    """Alias for /info — returns live Hardhat/EVM connectivity and contract metadata."""
    return get_blockchain_info()


def _handle_register(payload: BlockchainStoreRequest, current_user: dict) -> dict:
    conn = get_connection()
    try:
        batch_row = conn.execute(
            "SELECT userId, cropType, ipfsHash, grade FROM batches WHERE batchId = ?",
            (payload.batchId,),
        ).fetchone()
    finally:
        conn.close()

    if not batch_row:
        raise HTTPException(status_code=404, detail=f"Batch '{payload.batchId}' not found")

    is_admin = current_user.get("role") == "admin"
    is_owner = batch_row["userId"] == current_user.get("id")
    if not (is_admin or is_owner):
        raise HTTPException(
            status_code=403,
            detail="Access denied: only the batch owner or an admin can store blockchain records",
        )

    crop_type = payload.cropType or batch_row["cropType"] or "Produce"
    ipfs_cid = payload.ipfsHash or batch_row["ipfsHash"]
    grade = payload.grade or batch_row["grade"]

    result = register_batch_on_chain(
        batch_id=payload.batchId,
        crop_type=crop_type,
        ipfs_cid=ipfs_cid,
        quality_grade=grade,
        farmer_address=payload.farmerAddress,
    )

    if not result.get("success"):
        raise HTTPException(
            status_code=400,
            detail=f"Blockchain registration failed: {result.get('error')}",
        )

    tx_hash = result.get("txHash")
    if tx_hash:
        record_confirmed_tx(
            batch_id=payload.batchId,
            tx_hash=tx_hash,
            contract_address=result.get("contractAddress") or "",
            network_id=result.get("chainId"),
            block_number=result.get("blockNumber"),
            action="registerBatch",
            ipfs_cid=result.get("ipfsCid"),
        )
        conn = get_connection()
        try:
            conn.execute(
                "UPDATE batches SET blockchainTxHash = ? WHERE batchId = ?",
                (tx_hash, payload.batchId),
            )
            conn.commit()
        finally:
            conn.close()

    return {
        "success": True,
        "batchId": payload.batchId,
        "txHash": tx_hash,
        "blockNumber": result.get("blockNumber"),
        "chainId": result.get("chainId"),
        "contractAddress": result.get("contractAddress"),
        "status": result.get("status"),
        "confirmed": True,
        "events": result.get("events", []),
    }


@router.post("/store")
def store_batch_on_chain(
    payload: BlockchainStoreRequest,
    current_user: dict = Depends(get_current_user),
):
    """Backward-compatible endpoint to register a batch on-chain."""
    return _handle_register(payload, current_user)


@router.post("/register")
def register_batch(
    payload: BlockchainStoreRequest,
    current_user: dict = Depends(get_current_user),
):
    """Register an existing batch on AgriTrustBatchRegistry with receipt confirmation."""
    return _handle_register(payload, current_user)


@router.get("/verify/{batch_id}")
def verify_batch_on_chain(batch_id: str):
    """Directly queries the smart contract to verify batch authenticity."""
    on_chain = get_batch_from_chain(batch_id)
    if not on_chain:
        raise HTTPException(
            status_code=404,
            detail=f"Batch '{batch_id}' is not recorded on the blockchain registry.",
        )

    return {
        "verified": True,
        "batchId": on_chain["batchId"],
        "cropType": on_chain.get("cropType"),
        "ipfsCid": on_chain["ipfsCid"],
        "qualityGrade": on_chain["qualityGrade"],
        "farmer": on_chain["farmer"],
        "status": on_chain["status"],
        "statusLabel": on_chain.get("statusLabel"),
        "contractAddress": on_chain.get("contractAddress"),
        "registeredAt": on_chain["registeredAt"],
        "updatedAt": on_chain["updatedAt"],
    }


@router.get("/batch/{batch_id}")
def get_blockchain_batch_record(batch_id: str):
    """Return on-chain state plus confirmed SQLite transaction history for a batch."""
    on_chain = get_batch_from_chain(batch_id)
    conn = get_connection()
    try:
        tx_rows = conn.execute(
            "SELECT * FROM blockchain_transactions WHERE batchId = ? ORDER BY id DESC",
            (batch_id,),
        ).fetchall()
    finally:
        conn.close()

    if not on_chain and not tx_rows:
        raise HTTPException(status_code=404, detail=f"No blockchain record found for '{batch_id}'")

    return {
        "batchId": batch_id,
        "onChain": on_chain,
        "transactions": [dict(r) for r in tx_rows],
    }


@router.get("/transaction/{tx_hash}")
def get_tx_by_hash(tx_hash: str):
    """Query live EVM node for transaction receipt and decoded contract events."""
    details = get_transaction_details(tx_hash)
    if not details:
        raise HTTPException(status_code=404, detail=f"Transaction '{tx_hash}' not found on connected node")
    return details
