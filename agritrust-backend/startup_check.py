"""
startup_check.py — Auto-deploy smart contract if not reachable.
Called from main.py on FastAPI startup.
"""
import os
import subprocess
import logging

logger = logging.getLogger(__name__)


def _update_env_file(key: str, value: str):
    """Write/update a key=value line in the backend .env file."""
    env_path = os.path.join(os.path.dirname(__file__), ".env")
    lines = []
    if os.path.exists(env_path):
        with open(env_path) as f:
            lines = f.readlines()

    found = False
    new_lines = []
    for line in lines:
        if line.startswith(f"{key}="):
            new_lines.append(f"{key}={value}\n")
            found = True
        else:
            new_lines.append(line)
    if not found:
        new_lines.append(f"{key}={value}\n")

    with open(env_path, "w") as f:
        f.writelines(new_lines)
    logger.info("Updated .env: %s=%s", key, value)


def ensure_contract_deployed():
    """
    Check if the smart contract is reachable on the blockchain.
    If not (e.g. after a Hardhat restart), auto-deploy and update CONTRACT_ADDRESS.
    """
    try:
        from services.blockchain import get_blockchain_info, get_web3
        w3 = get_web3()
        if not w3 or not w3.is_connected():
            logger.warning("⚠️  Hardhat/blockchain node is not reachable — skipping auto-deploy.")
            return
        info = get_blockchain_info()
        addr = info.get("contractAddress")
        if info.get("connected") and addr and w3.eth.get_code(addr) not in (b"", b"\x00"):
            logger.info("✅ Smart contract reachable at %s", addr)
            return
        logger.warning("⚠️  Contract not deployed at %s — attempting auto-deploy…", addr or "unset")
    except Exception as e:
        logger.warning("⚠️  Contract check failed (%s) — attempting auto-deploy…", e)

    # Locate the contracts directory (sibling of backend)
    contracts_dir = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "agritrust-contracts")
    )

    if not os.path.isdir(contracts_dir):
        logger.error("Contracts directory not found: %s", contracts_dir)
        return

    try:
        result = subprocess.run(
            ["npx", "hardhat", "run", "scripts/deploy.js", "--network", "localhost"],
            cwd=contracts_dir,
            capture_output=True,
            text=True,
            timeout=90,
        )
        output = result.stdout + result.stderr
        logger.debug("Deploy output:\n%s", output)

        # Parse address from deploy output (e.g. "Contract deployed to: 0x...")
        new_address = None
        for line in output.split("\n"):
            stripped = line.strip()
            for token in stripped.split():
                if token.startswith("0x") and len(token) == 42:
                    new_address = token
                    break
            if new_address:
                break

        if new_address:
            os.environ["CONTRACT_ADDRESS"] = new_address
            _update_env_file("CONTRACT_ADDRESS", new_address)
            logger.info("✅ Auto-deployed contract to %s", new_address)
        else:
            logger.error(
                "Auto-deploy ran but could not parse address.\nOutput: %s", output[:500]
            )
    except FileNotFoundError:
        logger.error("npx not found — ensure Node.js is installed and in PATH")
    except subprocess.TimeoutExpired:
        logger.error("Auto-deploy timed out after 90 seconds")
    except Exception as exc:
        logger.error("Auto-deploy failed: %s", exc)
