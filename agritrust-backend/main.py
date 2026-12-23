import os
import time
from collections import defaultdict
from threading import Lock
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from database import get_connection, init_db
from routers import batches, ml, auth, orders, ipfs, blockchain, admin, datasets, payments, locations, maps, delivery, market, assistant, warehouse
from startup_check import ensure_contract_deployed

# Initialize DB tables on startup (never drops existing data)
init_db()

app = FastAPI(
    title="AgriTrust ML API",
    description="Backend API for AgriTrust ML — Decentralized Agricultural Supply Chain",
    version="1.0.0",
)

# CORS — allow React dev server origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve uploaded crop images as static files
os.makedirs("uploads", exist_ok=True)
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

# Register routers
app.include_router(auth.router)
app.include_router(batches.router)
app.include_router(ml.router)
app.include_router(orders.router)
app.include_router(ipfs.router)
app.include_router(blockchain.router)
app.include_router(admin.router)
app.include_router(datasets.router)
app.include_router(payments.router)
app.include_router(locations.router)
app.include_router(maps.router)
app.include_router(delivery.router)
app.include_router(market.router)
app.include_router(assistant.router)
app.include_router(warehouse.router)


# Security headers + lightweight sliding-window rate limiting on auth/ML/AI POST endpoints
_RATE_BUCKETS: dict[str, list[float]] = defaultdict(list)
_RATE_LOCK = Lock()
_RATE_LIMITED_PATHS = {
    "/api/auth/login",
    "/api/auth/register",
    "/api/auth/forgot-password",
    "/api/ml/analyze",
    "/api/assistant/chat",
}


@app.middleware("http")
async def security_and_rate_limit_middleware(request: Request, call_next):
    if request.method == "POST" and request.url.path in _RATE_LIMITED_PATHS:
        max_per_min = int(os.getenv("RATE_LIMIT_MAX_PER_MIN", "120"))
        client_ip = request.client.host if request.client else "unknown"
        key = f"{client_ip}:{request.url.path}"
        now = time.time()
        with _RATE_LOCK:
            recent = [t for t in _RATE_BUCKETS[key] if now - t < 60.0]
            if len(recent) >= max_per_min:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Too many requests. Please wait a minute before retrying."},
                )
            recent.append(now)
            _RATE_BUCKETS[key] = recent

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.on_event("startup")
async def on_startup():
    """Auto-deploy smart contract if it's not reachable (e.g. after Hardhat restart)."""
    ensure_contract_deployed()


@app.get("/")
def root():
    return {"message": "AgriTrust ML API is running", "version": "1.0.0"}


@app.get("/health")
def health():
    db_ok = False
    try:
        conn = get_connection()
        conn.execute("SELECT 1").fetchone()
        conn.close()
        db_ok = True
    except Exception:
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "database": "connected" if db_ok else "error"}

