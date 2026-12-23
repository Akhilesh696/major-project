"""
Blockchain Service for AgriTrust ML Backend.
Interacts with AgriTrustBatchRegistry smart contract via Web3.py.
Every transaction is confirmed via actual EVM transaction receipt (receipt.status == 1).
Private keys are read strictly from backend environment variables and never exposed.
"""
import os
import json
import logging
from typing import Optional, Dict, Any, List
from web3 import Web3

try:
    from dotenv import load_dotenv
    backend_env = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
    if os.path.exists(backend_env):
        load_dotenv(backend_env)
    else:
        load_dotenv()
except ImportError:
    pass

logger = logging.getLogger(__name__)

BLOCKCHAIN_RPC_URL = os.getenv("BLOCKCHAIN_RPC_URL", "http://127.0.0.1:8545")
CONTRACT_ADDRESS = os.getenv("CONTRACT_ADDRESS", "")
DEPLOYER_PRIVATE_KEY = os.getenv("DEPLOYER_PRIVATE_KEY", "")

ABI_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "abi", "AgriTrustBatchRegistry.json")

STATUS_MAP: Dict[str, int] = {
    "Registered": 0,
    "Processing": 0,
    "InTransit": 1,
    "Available": 1,
    "Delivered": 2,
    "Purchased": 3,
    "Cancelled": 4,
    "Rejected": 4,
}
ENUM_TO_STATUS = {0: "Registered", 1: "InTransit", 2: "Delivered", 3: "Purchased", 4: "Cancelled"}

_w3: Optional[Web3] = None
_contract = None
_abi: Optional[list] = None


def get_web3() -> Optional[Web3]:
    global _w3
    rpc_url = os.getenv("BLOCKCHAIN_RPC_URL", BLOCKCHAIN_RPC_URL)
    if _w3 is not None and _w3.is_connected():
        return _w3
    try:
        w3 = Web3(Web3.HTTPProvider(rpc_url))
        if w3.is_connected():
            _w3 = w3
            return _w3
        logger.warning("Blockchain node not reachable at %s", rpc_url)
        return None
    except Exception as exc:
        logger.warning("Failed to connect to blockchain node: %s", exc)
        return None


def get_contract_abi() -> Optional[list]:
    global _abi
    if _abi is not None:
        return _abi
    if not os.path.exists(ABI_PATH):
        logger.warning("Contract ABI file not found at %s", ABI_PATH)
        return None
    try:
        with open(ABI_PATH, "r", encoding="utf-8") as f:
            _abi = json.load(f)
        return _abi
    except Exception as exc:
        logger.error("Failed to load contract ABI: %s", exc)
        return None


def get_contract():
    global _contract
    w3 = get_web3()
    if not w3:
        return None

    address = os.getenv("CONTRACT_ADDRESS", CONTRACT_ADDRESS).strip()
    if not address or not Web3.is_address(address):
        logger.warning("CONTRACT_ADDRESS not configured or invalid: '%s'", address)
        return None

    checksummed = Web3.to_checksum_address(address)
    if _contract is not None and _contract.address.lower() == checksummed.lower():
        return _contract

    abi = get_contract_abi()
    if not abi:
        return None

    try:
        _contract = w3.eth.contract(address=checksummed, abi=abi)
        return _contract
    except Exception as exc:
        logger.error("Failed to initialize contract: %s", exc)
        return None


def _format_tx_hash(tx_hash_bytes_or_hex) -> str:
    raw_hex = tx_hash_bytes_or_hex.hex() if hasattr(tx_hash_bytes_or_hex, "hex") else str(tx_hash_bytes_or_hex)
    return raw_hex if raw_hex.startswith("0x") else f"0x{raw_hex}"


def _decode_events(contract, receipt) -> List[Dict[str, Any]]:
    events: List[Dict[str, Any]] = []
    if not contract or not receipt:
        return events
    for ev_name in ("BatchRegistered", "BatchStatusUpdated"):
        try:
            decoded = getattr(contract.events, ev_name)().process_receipt(receipt)
            for item in decoded:
                args = {k: (v if not isinstance(v, bytes) else v.hex()) for k, v in dict(item["args"]).items()}
                events.append({"event": ev_name, "args": args, "blockNumber": item["blockNumber"]})
        except Exception:
            pass
    return events


def register_batch_on_chain(
    batch_id: str,
    crop_type: str = "Tomato",
    ipfs_cid: Optional[str] = None,
    quality_grade: Optional[str] = None,
    farmer_address: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Submits a real transaction to register a batch on AgriTrustBatchRegistry.
    Requires receipt.status == 1 to return success=True.
    """
    w3 = get_web3()
    contract = get_contract()
    private_key = os.getenv("DEPLOYER_PRIVATE_KEY", DEPLOYER_PRIVATE_KEY).strip()

    if not w3 or not contract or not private_key:
        err_msg = "Blockchain service not configured (RPC, contract address, or private key missing)."
        logger.warning(err_msg)
        return {"success": False, "txHash": None, "error": err_msg, "status": "Failed"}

    try:
        account = w3.eth.account.from_key(private_key)

        if contract.functions.batchExists(batch_id).call():
            return {
                "success": False,
                "txHash": None,
                "error": "Batch already exists on-chain",
                "status": "Duplicate",
            }

        crop = crop_type.strip() if crop_type and crop_type.strip() else "Produce"
        cid = ipfs_cid.strip() if ipfs_cid and ipfs_cid.strip() else "pending_ipfs_upload"
        grade = quality_grade.strip() if quality_grade and quality_grade.strip() else "Ungraded"
        farmer_acc = (
            Web3.to_checksum_address(farmer_address)
            if farmer_address and Web3.is_address(farmer_address)
            else account.address
        )

        nonce = w3.eth.get_transaction_count(account.address)
        tx = contract.functions.registerBatch(
            batch_id, crop, cid, grade, farmer_acc
        ).build_transaction({
            "from": account.address,
            "nonce": nonce,
            "gas": 400000,
            "gasPrice": w3.eth.gas_price,
        })

        signed = w3.eth.account.sign_transaction(tx, private_key=private_key)
        tx_hash_bytes = w3.eth.send_raw_transaction(signed.raw_transaction)
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash_bytes, timeout=20)
        tx_hash_str = _format_tx_hash(tx_hash_bytes)
        events = _decode_events(contract, receipt)

        if receipt.status == 1:
            return {
                "success": True,
                "txHash": tx_hash_str,
                "blockNumber": receipt.blockNumber,
                "chainId": w3.eth.chain_id,
                "contractAddress": contract.address,
                "gasUsed": receipt.gasUsed,
                "ipfsCid": cid,
                "status": "Confirmed",
                "events": events,
                "error": None,
            }
        return {
            "success": False,
            "txHash": tx_hash_str,
            "blockNumber": receipt.blockNumber,
            "status": "Reverted",
            "error": "Transaction reverted by EVM",
        }
    except Exception as exc:
        logger.error("Failed to register batch on blockchain: %s", exc)
        return {"success": False, "txHash": None, "error": str(exc), "status": "Error"}


def update_batch_status_on_chain(batch_id: str, new_status_str: str) -> Dict[str, Any]:
    w3 = get_web3()
    contract = get_contract()
    private_key = os.getenv("DEPLOYER_PRIVATE_KEY", DEPLOYER_PRIVATE_KEY).strip()

    if not w3 or not contract or not private_key:
        return {"success": False, "txHash": None, "error": "Blockchain service not configured for status update."}

    try:
        account = w3.eth.account.from_key(private_key)
        if not contract.functions.batchExists(batch_id).call():
            return {"success": False, "txHash": None, "error": "Batch does not exist on-chain"}

        status_enum = STATUS_MAP.get(new_status_str, 0)
        nonce = w3.eth.get_transaction_count(account.address)
        tx = contract.functions.updateBatchStatus(batch_id, status_enum).build_transaction({
            "from": account.address,
            "nonce": nonce,
            "gas": 250000,
            "gasPrice": w3.eth.gas_price,
        })

        signed = w3.eth.account.sign_transaction(tx, private_key=private_key)
        tx_hash_bytes = w3.eth.send_raw_transaction(signed.raw_transaction)
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash_bytes, timeout=20)
        tx_hash_str = _format_tx_hash(tx_hash_bytes)
        events = _decode_events(contract, receipt)

        if receipt.status == 1:
            return {
                "success": True,
                "txHash": tx_hash_str,
                "blockNumber": receipt.blockNumber,
                "chainId": w3.eth.chain_id,
                "contractAddress": contract.address,
                "gasUsed": receipt.gasUsed,
                "status": "Confirmed",
                "events": events,
            }
        return {
            "success": False,
            "txHash": tx_hash_str,
            "blockNumber": receipt.blockNumber,
            "status": "Reverted",
            "error": "Transaction reverted by EVM",
        }
    except Exception as exc:
        logger.error("Failed to update batch status on-chain: %s", exc)
        return {"success": False, "txHash": None, "error": str(exc)}


def get_batch_from_chain(batch_id: str) -> Optional[Dict[str, Any]]:
    contract = get_contract()
    if not contract:
        return None
    try:
        if not contract.functions.batchExists(batch_id).call():
            return None
        data = contract.functions.getBatch(batch_id).call()
        status_code = data[5]
        return {
            "batchId": data[0],
            "cropType": data[1],
            "ipfsCid": data[2],
            "qualityGrade": data[3],
            "farmer": data[4],
            "status": status_code,
            "statusLabel": ENUM_TO_STATUS.get(status_code, "Unknown"),
            "registeredAt": data[6],
            "updatedAt": data[7],
            "contractAddress": contract.address,
            "verified": True,
        }
    except Exception as exc:
        logger.error("Error reading batch from chain: %s", exc)
        return None


def get_transaction_details(tx_hash: str) -> Optional[Dict[str, Any]]:
    w3 = get_web3()
    contract = get_contract()
    if not w3:
        return None
    try:
        tx = w3.eth.get_transaction(tx_hash)
        receipt = w3.eth.get_transaction_receipt(tx_hash)
        events = _decode_events(contract, receipt) if contract else []
        return {
            "txHash": _format_tx_hash(tx_hash),
            "confirmed": receipt.status == 1,
            "status": "Confirmed" if receipt.status == 1 else "Reverted",
            "blockNumber": receipt.blockNumber,
            "chainId": w3.eth.chain_id,
            "gasUsed": receipt.gasUsed,
            "from": tx["from"],
            "to": tx["to"],
            "events": events,
        }
    except Exception as exc:
        logger.warning("Transaction %s lookup failed: %s", tx_hash, exc)
        return None


def get_blockchain_info() -> Dict[str, Any]:
    w3 = get_web3()
    contract = get_contract()
    connected = w3 is not None and w3.is_connected()
    deployed = False
    total_batches = 0
    if contract and connected:
        try:
            code = w3.eth.get_code(contract.address)
            if code and len(code) > 0:
                deployed = True
                total_batches = contract.functions.getTotalBatches().call()
        except Exception:
            deployed = False
            total_batches = 0
    return {
        "connected": connected and deployed,
        "networkName": "Hardhat Local" if (connected and deployed) else ("Hardhat Node (Contract Undeployed)" if connected else "Offline"),
        "rpcUrl": os.getenv("BLOCKCHAIN_RPC_URL", BLOCKCHAIN_RPC_URL),
        "contractAddress": contract.address if contract else None,
        "blockNumber": w3.eth.block_number if connected else None,
        "chainId": w3.eth.chain_id if connected else None,
        "totalBatches": total_batches,
        "simulateBlockchain": False,
    }
