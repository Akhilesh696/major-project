"""
Performance Benchmark Script for AgriTrust-ML.
Measures actual ML model load/inference latency, SQLite query times, and FastAPI endpoint response times.
"""
import glob
import json
import os
import sys
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from fastapi.testclient import TestClient
from database import get_connection
from main import app
from ml.registry import get_crop_config
from routers.auth import create_access_token
from routers.ml import _MODEL_CACHE, _load_model_entry, _resolve_model_for_crop


def benchmark_ml(client: TestClient):
    sample_glob = os.path.join(BASE_DIR, "datasets", "processed", "tomato", "test", "fresh", "*.*")
    samples = glob.glob(sample_glob)
    if not samples:
        return {"status": "no_sample_image_found"}
    sample_path = samples[0]
    with open(sample_path, "rb") as f:
        img_bytes = f.read()

    # Clear cache to measure true cold load
    _MODEL_CACHE.clear()
    crop_cfg = get_crop_config("Tomato")
    model_meta = _resolve_model_for_crop(crop_cfg)
    t0 = time.perf_counter()
    loaded = _load_model_entry(model_meta)
    cold_load_ms = (time.perf_counter() - t0) * 1000.0

    # Measure cached POST /api/ml/analyze end-to-end API latency (5 runs)
    times_ms = []
    last_json = None
    for _ in range(5):
        s = time.perf_counter()
        resp = client.post(
            "/api/ml/analyze",
            data={"cropType": "Tomato"},
            files={"image": (os.path.basename(sample_path), img_bytes, "image/jpeg")},
        )
        times_ms.append((time.perf_counter() - s) * 1000.0)
        if resp.status_code == 200:
            last_json = resp.json()

    return {
        "modelName": loaded["model_name"],
        "modelVersion": loaded["model_version"],
        "device": str(loaded["device"]),
        "coldLoadMs": round(cold_load_ms, 2),
        "cachedApiInferenceAvgMs": round(sum(times_ms) / len(times_ms), 2),
        "cachedApiInferenceMinMs": round(min(times_ms), 2),
        "cachedApiInferenceMaxMs": round(max(times_ms), 2),
        "sampleImage": os.path.basename(sample_path),
        "samplePrediction": (last_json.get("qualityCategory") or last_json.get("grade")) if last_json else None,
        "sampleConfidence": last_json.get("confidence") if last_json else None,
    }


def benchmark_sqlite():
    conn = get_connection()
    results = {}
    try:
        queries = {
            "count_batches": ("SELECT COUNT(*) FROM batches", ()),
            "count_market_prices": ("SELECT COUNT(*) FROM market_prices", ()),
            "latest_tomato_karnataka": (
                """
                SELECT marketId, marketName, modalPrice, priceDate
                FROM market_prices
                WHERE cropName = ? AND state = ?
                ORDER BY priceDate DESC LIMIT 20
                """,
                ("Tomato", "Karnataka"),
            ),
            "market_agg_by_crop": (
                "SELECT cropName, COUNT(*) as cnt, AVG(modalPrice) as avg_p FROM market_prices GROUP BY cropName",
                (),
            ),
        }
        for name, (sql, params) in queries.items():
            t0 = time.perf_counter()
            rows = conn.execute(sql, params).fetchall()
            dt = (time.perf_counter() - t0) * 1000.0
            results[name] = {"latencyMs": round(dt, 2), "rowCount": len(rows)}
    finally:
        conn.close()
    return results


def benchmark_endpoints(client: TestClient):
    headers = {}
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "demo.farmer@agritrust.local", "password": "DemoFarmer@123"},
    )
    if login_resp.status_code == 200 and login_resp.json().get("token"):
        headers = {"Authorization": f"Bearer {login_resp.json()['token']}"}

    timings = {}
    gets = [
        ("GET /health", "/health", False),
        ("GET /api/ml/crops", "/api/ml/crops", False),
        ("GET /api/market/vegetables", "/api/market/vegetables", False),
        ("GET /api/market/prices?vegetable=Tomato&limit=20", "/api/market/prices?vegetable=Tomato&limit=20", False),
        ("GET /api/forecast/Tomato", "/api/forecast/Tomato?state=Karnataka", False),
    ]
    for label, path, auth_req in gets:
        t0 = time.perf_counter()
        resp = client.get(path, headers=headers if auth_req else None)
        dt = (time.perf_counter() - t0) * 1000.0
        timings[label] = {"status": resp.status_code, "latencyMs": round(dt, 2)}

    if headers:
        for lang in ("en", "kn", "hi"):
            t0 = time.perf_counter()
            resp = client.post(
                "/api/assistant/chat",
                json={"question": "Best Tomato market price?", "language": lang},
                headers=headers,
            )
            dt = (time.perf_counter() - t0) * 1000.0
            timings[f"POST /api/assistant/chat ({lang})"] = {"status": resp.status_code, "latencyMs": round(dt, 2)}

    return timings


if __name__ == "__main__":
    test_client = TestClient(app)
    report = {
        "ml": benchmark_ml(test_client),
        "sqlite": benchmark_sqlite(),
        "endpoints": benchmark_endpoints(test_client),
    }
    print(json.dumps(report, indent=2))
