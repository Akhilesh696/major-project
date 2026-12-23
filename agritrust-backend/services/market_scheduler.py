"""
Phase 8 Step 13: Scheduled Market Data Ingestion & Freshness Monitor.
Attempts live data.gov.in AGMARKNET ingestion, logs outcomes, and notifies admins if unavailable.
Never pretends scheduled ingestion succeeded when external source is unavailable.
"""
import logging
from datetime import datetime, timezone
from database import get_connection
from services.market_etl import fetch_data_gov_in_agmarknet

logger = logging.getLogger(__name__)


def run_scheduled_market_ingestion(state: str = "Karnataka") -> dict:
    res = fetch_data_gov_in_agmarknet(state=state)
    if res.get("status") != "Success":
        conn = get_connection()
        try:
            now = datetime.now(timezone.utc).isoformat()
            admins = conn.execute("SELECT id FROM users WHERE role = 'admin'").fetchall()
            for adm in admins:
                conn.execute(
                    "INSERT INTO notifications (userId, orderId, type, title, message, createdAt) VALUES (?, NULL, 'etl_failed', 'Scheduled Market ETL Incomplete', ?, ?)",
                    (adm["id"], f"AGMARKNET scheduled ingestion status: {res.get('status')} ({res.get('reason', 'unknown')})", now),
                )
            conn.commit()
        finally:
            conn.close()
    return res
