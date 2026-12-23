"""
Phase 8: Agricultural Market Data ETL Pipeline (Extract, Transform, Load).
Sources:
1. data.gov.in AGMARKNET API (live when DATA_GOV_IN_API_KEY is configured)
2. MIT-licensed AGMARKNET Tomato dataset (asif-data/india-agri-price-intelligence)
3. MIT-licensed AGMARKNET Onion dataset (amitkaps/onions-dataset)
4. Manual CSV import endpoint for any of the 20 supported vegetables
Never fabricates market prices.
"""
import os
import re
import io
import uuid
import logging
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List

import pandas as pd
import requests

from database import get_connection

logger = logging.getLogger(__name__)

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKET_RAW_DIR = os.path.join(BACKEND_DIR, "datasets", "market_raw")

DATA_GOV_RESOURCE_URL = "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070"

VEGETABLE_ALIASES = {
    "tomato": "Tomato",
    "potato": "Potato",
    "onion": "Onion",
    "carrot": "Carrot",
    "cabbage": "Cabbage",
    "cauliflower": "Cauliflower",
    "brinjal": "Brinjal",
    "eggplant": "Brinjal",
    "capsicum": "Capsicum",
    "green chilli": "Green Chilli",
    "chilli green": "Green Chilli",
    "cucumber": "Cucumber",
    "beans": "Beans",
    "french beans": "Beans",
    "okra": "Okra",
    "bhindi": "Okra",
    "ladies finger": "Okra",
    "spinach": "Spinach",
    "palak": "Spinach",
    "radish": "Radish",
    "beetroot": "Beetroot",
    "pumpkin": "Pumpkin",
    "bottle gourd": "Bottle Gourd",
    "bitter gourd": "Bitter Gourd",
    "green peas": "Green Peas",
    "peas wet": "Green Peas",
    "sweet corn": "Sweet Corn",
}

# Verified reference coordinates for major Karnataka & Indian APMCs (used for Maps distance)
KNOWN_MARKET_COORDS = {
    "bengaluru": (12.9716, 77.5946, "Bengaluru Urban", "Karnataka"),
    "bangalore": (12.9716, 77.5946, "Bengaluru Urban", "Karnataka"),
    "kolar": (13.1367, 78.1291, "Kolar", "Karnataka"),
    "chintamani": (13.4020, 78.0551, "Chikkaballapur", "Karnataka"),
    "chikkaballapur": (13.4355, 77.7315, "Chikkaballapur", "Karnataka"),
    "chickballapur": (13.4355, 77.7315, "Chikkaballapur", "Karnataka"),
    "srinivasapur": (13.3401, 78.2143, "Kolar", "Karnataka"),
    "mysore": (12.2958, 76.6394, "Mysuru", "Karnataka"),
    "mysuru": (12.2958, 76.6394, "Mysuru", "Karnataka"),
    "hubli": (15.3647, 75.1240, "Dharwad", "Karnataka"),
    "belgaum": (15.8497, 74.4977, "Belagavi", "Karnataka"),
    "belagavi": (15.8497, 74.4977, "Belagavi", "Karnataka"),
    "davanagere": (14.4644, 75.9218, "Davanagere", "Karnataka"),
    "dhavangere": (14.4644, 75.9218, "Davanagere", "Karnataka"),
    "hassan": (13.0033, 76.1004, "Hassan", "Karnataka"),
    "shimoga": (13.9299, 75.5681, "Shivamogga", "Karnataka"),
    "bijapur": (16.8302, 75.7100, "Vijayapura", "Karnataka"),
    "raichur": (16.2076, 77.3463, "Raichur", "Karnataka"),
    "tumkur": (13.3379, 77.1173, "Tumakuru", "Karnataka"),
    "mandya": (12.5218, 76.8951, "Mandya", "Karnataka"),
    "ramanagara": (12.7150, 77.2813, "Ramanagara", "Karnataka"),
    "hoskote": (13.0707, 77.7982, "Bengaluru Rural", "Karnataka"),
    "madanapalle": (13.5503, 78.5029, "Annamayya", "Andhra Pradesh"),
    "lasalgaon": (20.1456, 74.2286, "Nashik", "Maharashtra"),
}


def normalize_vegetable(name: str) -> Optional[str]:
    key = " ".join((name or "").strip().lower().split())
    return VEGETABLE_ALIASES.get(key)


def make_market_id(state: str, market_name: str) -> str:
    s = re.sub(r"[^A-Z0-9]+", "", (state or "IND").upper())[:3]
    m = re.sub(r"[^A-Z0-9]+", "_", (market_name or "MKT").upper()).strip("_")[:24]
    return f"MKT-{s}-{m}"


def _clean_float(val) -> Optional[float]:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    s = str(val).replace(",", "").strip()
    if not s or s.lower() in ("nan", "nr", "na", "-"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _parse_date(val) -> Optional[str]:
    s = str(val or "").strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%b/%Y", "%d/%m/%Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def _infer_coords_and_state(market_name: str, state: Optional[str], district: Optional[str]):
    m_low = (market_name or "").lower()
    for token, (lat, lng, k_dist, k_state) in KNOWN_MARKET_COORDS.items():
        if token in m_low:
            return lat, lng, (district or k_dist), (state or k_state)
    if "(knt)" in m_low:
        return None, None, district, "Karnataka"
    return None, None, district, (state or "India")


def _to_inr_per_kg(price: float, price_unit: str) -> float:
    unit_low = (price_unit or "quintal").lower()
    if "kg" in unit_low:
        return round(price, 2)
    # Default AGMARKNET unit is Rs./Quintal (100 kg)
    return round(price / 100.0, 2)


def run_etl_dataframe(
    df: pd.DataFrame,
    source_name: str,
    source_url: str,
    default_crop: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Transform & load a raw market DataFrame into market_prices & agricultural_markets.
    """
    job_id = f"ETL-{uuid.uuid4().hex[:8].upper()}"
    started_at = datetime.now(timezone.utc).isoformat()
    extracted = len(df)
    loaded = 0
    dups = 0
    outliers = 0
    failed = 0

    conn = get_connection()
    try:
        veg_rows = conn.execute("SELECT cropId, cropName FROM market_vegetables").fetchall()
        crop_id_map = {r["cropName"]: r["cropId"] for r in veg_rows}
        retrieval_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        now_ts = datetime.now(timezone.utc).isoformat()

        # Column aliases across AGMARKNET / eNAM / GitHub CSVs
        col_map = {c.lower().strip(): c for c in df.columns}
        c_state = col_map.get("state")
        c_dist = col_map.get("district")
        c_mkt = col_map.get("market") or col_map.get("market name")
        c_crop = col_map.get("commodity") or col_map.get("vegetable") or col_map.get("crop")
        c_var = col_map.get("variety")
        c_min = col_map.get("min price") or col_map.get("min_price") or col_map.get("price minimum (rs/q)")
        c_max = col_map.get("max price") or col_map.get("max_price") or col_map.get("price maximum (rs/q)")
        c_mod = col_map.get("modal price") or col_map.get("modal_price") or col_map.get("modal price (rs/q)")
        c_unit = col_map.get("price unit")
        c_arr = col_map.get("arrival quantity") or col_map.get("arrival(q)") or col_map.get("arrivals")
        c_date = col_map.get("arrival date") or col_map.get("arrival_date") or col_map.get("date")

        seen_keys = set()
        batch_rows = []
        market_rows = {}

        for _, row in df.iterrows():
            raw_crop = str(row[c_crop]).strip() if c_crop else (default_crop or "")
            crop_name = normalize_vegetable(raw_crop)
            if not crop_name or crop_name not in crop_id_map:
                failed += 1
                continue

            market_name = str(row[c_mkt]).strip() if c_mkt else ""
            if not market_name or market_name.lower() == "nan":
                failed += 1
                continue

            p_date = _parse_date(row[c_date]) if c_date else None
            if not p_date:
                failed += 1
                continue

            p_unit = str(row[c_unit]) if c_unit else "Rs.Quintal"
            mod_raw = _clean_float(row[c_mod]) if c_mod else None
            min_raw = _clean_float(row[c_min]) if c_min else mod_raw
            max_raw = _clean_float(row[c_max]) if c_max else mod_raw
            if mod_raw is None or mod_raw <= 0:
                failed += 1
                continue

            mod_kg = _to_inr_per_kg(mod_raw, p_unit)
            min_kg = _to_inr_per_kg(min_raw if min_raw is not None else mod_raw, p_unit)
            max_kg = _to_inr_per_kg(max_raw if max_raw is not None else mod_raw, p_unit)

            # Price range & outlier sanity check (0.5 - 500 INR/kg)
            if not (0.5 <= mod_kg <= 500.0) or min_kg > max_kg:
                outliers += 1
                continue

            raw_state = str(row[c_state]).strip() if c_state and not pd.isna(row[c_state]) else None
            raw_dist = str(row[c_dist]).strip() if c_dist and not pd.isna(row[c_dist]) else None
            lat, lng, dist, state = _infer_coords_and_state(market_name, raw_state, raw_dist)
            market_id = make_market_id(state, market_name)

            dedup_key = (crop_name, market_id, p_date, source_name)
            if dedup_key in seen_keys:
                dups += 1
                continue
            seen_keys.add(dedup_key)

            arr_qty = _clean_float(row[c_arr]) if c_arr else None
            variety = str(row[c_var]).strip() if c_var and not pd.isna(row[c_var]) else None

            market_rows[market_id] = (market_id, market_name, dist, state, lat, lng)
            batch_rows.append((
                crop_id_map[crop_name], crop_name, market_id, market_name, dist, state,
                p_date, min_kg, max_kg, mod_kg, arr_qty, variety, "INR/kg",
                source_name, source_url, retrieval_date, now_ts,
            ))

        for m_row in market_rows.values():
            conn.execute(
                """
                INSERT INTO agricultural_markets (marketId, marketName, district, state, latitude, longitude)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(marketId) DO UPDATE SET
                  latitude = COALESCE(agricultural_markets.latitude, excluded.latitude),
                  longitude = COALESCE(agricultural_markets.longitude, excluded.longitude),
                  district = COALESCE(agricultural_markets.district, excluded.district)
                """,
                m_row,
            )

        before_changes = conn.total_changes
        conn.executemany(
            """
            INSERT OR IGNORE INTO market_prices
              (cropId, cropName, marketId, marketName, district, state,
               priceDate, minPrice, maxPrice, modalPrice, arrivalQuantity, variety,
               unit, source, sourceUrl, retrievalDate, lastUpdated)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            batch_rows,
        )
        loaded = conn.total_changes - before_changes
        dups += max(0, len(batch_rows) - loaded)

        finished_at = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            INSERT INTO market_etl_logs
              (jobId, source, sourceUrl, status, recordsExtracted, recordsLoaded,
               duplicatesSkipped, outliersFlagged, failedRecords, startedAt, finishedAt)
            VALUES (?, ?, ?, 'Success', ?, ?, ?, ?, ?, ?, ?)
            """,
            (job_id, source_name, source_url, extracted, loaded, dups, outliers, failed, started_at, finished_at),
        )
        conn.commit()
        return {
            "jobId": job_id,
            "source": source_name,
            "status": "Success",
            "recordsExtracted": extracted,
            "recordsLoaded": loaded,
            "duplicatesSkipped": dups,
            "outliersFlagged": outliers,
            "failedRecords": failed,
        }
    except Exception as exc:
        conn.rollback()
        finished_at = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            INSERT INTO market_etl_logs
              (jobId, source, sourceUrl, status, recordsExtracted, errorMessage, startedAt, finishedAt)
            VALUES (?, ?, ?, 'Failed', ?, ?, ?, ?)
            """,
            (job_id, source_name, source_url, extracted, str(exc), started_at, finished_at),
        )
        conn.commit()
        raise
    finally:
        conn.close()


def fetch_data_gov_in_agmarknet(state: str = "Karnataka", limit: int = 500) -> Dict[str, Any]:
    """Fetch live daily prices from data.gov.in AGMARKNET API if DATA_GOV_IN_API_KEY is configured."""
    api_key = (os.getenv("DATA_GOV_IN_API_KEY", "") or "").strip()
    if not api_key:
        return {"configured": False, "status": "Skipped", "reason": "DATA_GOV_IN_API_KEY not configured"}

    for attempt in range(2):
        try:
            resp = requests.get(
                DATA_GOV_RESOURCE_URL,
                params={"api-key": api_key, "format": "json", "limit": limit, "filters[state]": state},
                timeout=15,
            )
            if resp.status_code == 200:
                records = resp.json().get("records", [])
                if not records:
                    return {"configured": True, "status": "Empty", "recordsLoaded": 0}
                df = pd.DataFrame(records)
                return run_etl_dataframe(df, "AGMARKNET_data_gov_in", DATA_GOV_RESOURCE_URL)
        except Exception as exc:
            logger.warning("data.gov.in attempt %d failed: %s", attempt + 1, exc)

    return {"configured": True, "status": "Failed", "reason": "External API unreachable"}


def download_and_ingest_verified_public_datasets() -> List[Dict[str, Any]]:
    """
    Download and ingest MIT-licensed AGMARKNET historical datasets into SQLite.
    """
    os.makedirs(MARKET_RAW_DIR, exist_ok=True)
    results = []

    sources = [
        (
            "tomato_agmarknet_2025_2026.csv",
            "https://raw.githubusercontent.com/asif-data/india-agri-price-intelligence/main/data/daily_price_arrival_report.csv",
            "AGMARKNET (asif-data MIT)",
            "Tomato",
        ),
        (
            "onion_agmarknet_2022.csv",
            "https://raw.githubusercontent.com/amitkaps/onions-dataset/main/data/onions-2022.csv",
            "AGMARKNET (amitkaps MIT)",
            "Onion",
        ),
        (
            "onion_agmarknet_2021.csv",
            "https://raw.githubusercontent.com/amitkaps/onions-dataset/main/data/onions-2021.csv",
            "AGMARKNET (amitkaps MIT)",
            "Onion",
        ),
    ]

    for fname, url, src_name, default_crop in sources:
        local_path = os.path.join(MARKET_RAW_DIR, fname)
        if not os.path.exists(local_path):
            r = requests.get(url, timeout=30)
            r.raise_for_status()
            with open(local_path, "wb") as f:
                f.write(r.content)
        df = pd.read_csv(local_path)
        res = run_etl_dataframe(df, src_name, url, default_crop=default_crop)
        results.append(res)
    return results


if __name__ == "__main__":
    from database import init_db
    init_db()
    out = download_and_ingest_verified_public_datasets()
    for item in out:
        print(item)
