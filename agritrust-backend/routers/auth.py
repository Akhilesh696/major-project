"""
Authentication router — POST /api/auth/register, POST /api/auth/login

Implements:
- User registration with password hashing
- User login with JWT token generation
- Password validation using bcrypt
- Token-based authentication
"""
import os
import time
import hashlib
import random
import string
import logging
import bcrypt
from collections import defaultdict
from threading import Lock
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt

from database import get_connection
from schemas import UserRegister, UserLogin, AuthResponse, UserResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Security configuration
SECRET_KEY = os.getenv("JWT_SECRET_KEY", "agritrust-ml-secret-key-change-in-production-2026")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7  # 7 days
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_WINDOW_SECONDS = 300

_FAILED_ATTEMPTS: dict[str, list[float]] = defaultdict(list)
_LOCK_STATE = Lock()

bearer_scheme = HTTPBearer()


def _prepare_pw_bytes(password: str) -> bytes:
    """Encode password safely for bcrypt (pre-hash with SHA-256 only if >72 UTF-8 bytes)."""
    raw = password.encode("utf-8")
    if len(raw) > 72:
        return hashlib.sha256(raw).hexdigest().encode("ascii")
    return raw


def hash_password(password: str) -> str:
    """Hash a plain-text password using bcrypt."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(_prepare_pw_bytes(password), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain-text password against a hashed password."""
    try:
        return bcrypt.checkpw(_prepare_pw_bytes(plain_password), hashed_password.encode("utf-8"))
    except Exception:
        return False


def _check_login_lockout(email: str):
    now = time.time()
    with _LOCK_STATE:
        recent = [t for t in _FAILED_ATTEMPTS[email] if now - t < LOCKOUT_WINDOW_SECONDS]
        _FAILED_ATTEMPTS[email] = recent
        if len(recent) >= MAX_FAILED_ATTEMPTS:
            wait_sec = max(1, int(LOCKOUT_WINDOW_SECONDS - (now - recent[0])))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many failed login attempts. Please try again in {wait_sec} seconds or reset your password.",
            )


def _record_failed_login(email: str):
    now = time.time()
    with _LOCK_STATE:
        recent = [t for t in _FAILED_ATTEMPTS[email] if now - t < LOCKOUT_WINDOW_SECONDS]
        recent.append(now)
        _FAILED_ATTEMPTS[email] = recent


def _clear_failed_logins(email: str):
    with _LOCK_STATE:
        _FAILED_ATTEMPTS.pop(email, None)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create a JWT access token."""
    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire, "iat": int(now.timestamp())})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def row_to_dict(row) -> dict:
    """Convert SQLite Row to dict."""
    return dict(row) if row else None


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme)) -> dict:
    """
    Dependency: Extract and validate JWT token, return current user.
    Raises 401 if token is invalid or user not found.
    """
    token = credentials.credentials
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM users WHERE LOWER(email) = LOWER(?)", (email,)).fetchone()
        if row is None:
            raise credentials_exception
        user_dict = row_to_dict(row)
        if user_dict.get("status") != "active":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is inactive",
            )
        return user_dict
    finally:
        conn.close()


def require_role(*roles: str):
    """
    Dependency factory: Ensure user has one of the specified roles.
    Usage: Depends(require_role('farmer'))  or  Depends(require_role('admin','inspector'))
    """
    def role_checker(user: dict = Depends(get_current_user)) -> dict:
        if user.get("role") not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access forbidden: requires one of {list(roles)}"
            )
        return user
    return role_checker


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(user_data: UserRegister):
    """
    Register a new user.
    - Validates email uniqueness
    - Hashes password with bcrypt
    - Returns user and JWT token
    """
    conn = get_connection()
    try:
        norm_email = user_data.email.strip().lower()
        # Check if email already exists (case-insensitive)
        existing = conn.execute("SELECT id FROM users WHERE LOWER(email) = LOWER(?)", (norm_email,)).fetchone()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered"
            )
        
        # Validate password length
        if len(user_data.password.strip()) < 6:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password must be at least 6 characters"
            )
        
        # Hash password
        password_hash = hash_password(user_data.password)
        now = datetime.now(timezone.utc).isoformat()
        
        # Insert user
        cursor = conn.execute(
            """
            INSERT INTO users (name, email, password_hash, role, location, status, createdAt, lastLoginAt)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_data.name.strip(),
                norm_email,
                password_hash,
                user_data.role,
                (user_data.location or "").strip(),
                "active",
                now,
                now,
            ),
        )
        conn.commit()
        
        # Fetch created user
        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (cursor.lastrowid,)).fetchone()
        user_dict = row_to_dict(user_row)
        
        # Create access token
        token = create_access_token(data={"sub": user_dict["email"]})
        
        # Prepare response (exclude password_hash)
        user_response = UserResponse(
            id=user_dict["id"],
            name=user_dict["name"],
            email=user_dict["email"],
            role=user_dict["role"],
            location=user_dict.get("location"),
            status=user_dict["status"],
            createdAt=user_dict.get("createdAt")
        )
        
        logger.info(f"User registered: {user_data.email} as {user_data.role}")
        
        return AuthResponse(user=user_response, token=token)
        
    except HTTPException:
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        logger.error(f"Registration error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Registration failed"
        )
    finally:
        conn.close()


@router.post("/login", response_model=AuthResponse)
async def login(credentials: UserLogin):
    """
    Login with email and password.
    - Enforces brute-force lockout protection
    - Validates credentials (case-insensitive email)
    - Updates lastLoginAt and returns user and JWT token
    """
    norm_email = credentials.email.strip().lower()
    _check_login_lockout(norm_email)

    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM users WHERE LOWER(email) = LOWER(?)", (norm_email,)).fetchone()
        
        if not row:
            _record_failed_login(norm_email)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password"
            )
        
        user_dict = row_to_dict(row)
        
        if not verify_password(credentials.password, user_dict["password_hash"]):
            _record_failed_login(norm_email)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password"
            )
        
        if user_dict.get("status") != "active":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is inactive"
            )

        _clear_failed_logins(norm_email)
        now_iso = datetime.now(timezone.utc).isoformat()
        conn.execute("UPDATE users SET lastLoginAt = ? WHERE id = ?", (now_iso, user_dict["id"]))
        conn.commit()
        
        token = create_access_token(data={"sub": user_dict["email"], "role": user_dict["role"]})
        
        user_response = UserResponse(
            id=user_dict["id"],
            name=user_dict["name"],
            email=user_dict["email"],
            role=user_dict["role"],
            location=user_dict.get("location"),
            status=user_dict["status"],
            createdAt=user_dict.get("createdAt")
        )
        
        logger.info(f"User logged in: {user_dict['email']}")
        
        return AuthResponse(user=user_response, token=token)
        
    finally:
        conn.close()


@router.post("/refresh", response_model=AuthResponse)
async def refresh_token(user: dict = Depends(get_current_user)):
    """Issue a fresh JWT access token for an active authenticated user."""
    token = create_access_token(data={"sub": user["email"], "role": user["role"]})
    user_response = UserResponse(
        id=user["id"],
        name=user["name"],
        email=user["email"],
        role=user["role"],
        location=user.get("location"),
        status=user["status"],
        createdAt=user.get("createdAt"),
    )
    return AuthResponse(user=user_response, token=token)


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(user: dict = Depends(get_current_user)):
    """
    Get current authenticated user information.
    Requires valid JWT token.
    """
    return UserResponse(
        id=user["id"],
        name=user["name"],
        email=user["email"],
        role=user["role"],
        location=user.get("location"),
        status=user["status"],
        createdAt=user.get("createdAt")
    )


# ── Forgot Password / OTP Reset ───────────────────────────────────────────────

@router.post("/forgot-password")
async def forgot_password(body: dict):
    """
    Step 1 of password reset: generate OTP and store it.
    In production, send OTP via email. For demo, OTP is returned in response.
    """
    email = body.get("email", "").strip().lower()
    if not email:
        raise HTTPException(status_code=400, detail="Email is required")

    conn = get_connection()
    try:
        user = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="No account found with this email")

        # Generate 6-digit OTP valid for 10 minutes
        otp = "".join(random.choices(string.digits, k=6))
        expires_at = (datetime.utcnow() + timedelta(minutes=10)).isoformat()

        # Remove any existing OTP for this email, then insert new one
        conn.execute("DELETE FROM password_resets WHERE email = ?", (email,))
        conn.execute(
            "INSERT INTO password_resets (email, otp, expires_at) VALUES (?, ?, ?)",
            (email, otp, expires_at)
        )
        conn.commit()

        logger.info("Password reset OTP generated for %s", email)

        # In production, OTP must be delivered out-of-band (email/SMS) and never leaked in API JSON.
        # Only include OTP in response when explicitly enabled for local demo mode.
        resp = {"message": "If the account exists, an OTP has been generated.", "email": email}
        if os.getenv("ALLOW_DEMO_OTP", "false").lower() == "true":
            resp["otp"] = otp
        return resp

    finally:
        conn.close()


@router.post("/reset-password")
async def reset_password(body: dict):
    """
    Step 2 of password reset: verify OTP and update password.
    """
    email       = body.get("email", "").strip().lower()
    otp         = body.get("otp", "").strip()
    new_password = body.get("new_password", "")

    if not email or not otp or not new_password:
        raise HTTPException(status_code=400, detail="email, otp, and new_password are required")
    if len(new_password) < 6:
        raise HTTPException(status_code=422, detail="Password must be at least 6 characters")

    conn = get_connection()
    try:
        record = conn.execute(
            "SELECT * FROM password_resets WHERE email = ? AND otp = ?", (email, otp)
        ).fetchone()

        if not record:
            raise HTTPException(status_code=400, detail="Invalid OTP. Please request a new one.")

        record = dict(record)
        if datetime.fromisoformat(record["expires_at"]) < datetime.utcnow():
            conn.execute("DELETE FROM password_resets WHERE email = ?", (email,))
            conn.commit()
            raise HTTPException(status_code=400, detail="OTP has expired. Please request a new one.")

        # Update password
        new_hash = hash_password(new_password)
        conn.execute(
            "UPDATE users SET password_hash = ?, updatedAt = ? WHERE email = ?",
            (new_hash, datetime.utcnow().isoformat(), email)
        )
        # Clean up OTP record
        conn.execute("DELETE FROM password_resets WHERE email = ?", (email,))
        conn.commit()

        logger.info("Password reset successful for %s", email)
        return {"message": "Password reset successful. You can now log in with your new password."}

    finally:
        conn.close()


# ── Update Profile ────────────────────────────────────────────────────────────

@router.put("/me")
async def update_profile(body: dict, current_user: dict = Depends(get_current_user)):
    """Update the authenticated user's name and location."""
    name     = (body.get("name") or "").strip()
    location = (body.get("location") or "").strip()

    if not name:
        raise HTTPException(status_code=422, detail="Name cannot be empty")

    conn = get_connection()
    try:
        conn.execute(
            "UPDATE users SET name = ?, location = ?, updatedAt = ? WHERE id = ?",
            (name, location, datetime.utcnow().isoformat(), current_user["id"])
        )
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE id = ?", (current_user["id"],)).fetchone()
        u = dict(row)
        return UserResponse(
            id=u["id"], name=u["name"], email=u["email"],
            role=u["role"], location=u.get("location"),
            status=u["status"], createdAt=u.get("createdAt")
        )
    finally:
        conn.close()


@router.post("/me/change-password")
async def change_password(body: dict, current_user: dict = Depends(get_current_user)):
    """Change password for the authenticated user."""
    old_pwd = body.get("old_password", "")
    new_pwd = body.get("new_password", "")

    if not old_pwd or not new_pwd:
        raise HTTPException(status_code=400, detail="old_password and new_password are required")
    if len(new_pwd) < 6:
        raise HTTPException(status_code=422, detail="New password must be at least 6 characters")

    conn = get_connection()
    try:
        user = dict(conn.execute("SELECT * FROM users WHERE id = ?", (current_user["id"],)).fetchone())
        if not verify_password(old_pwd, user["password_hash"]):
            raise HTTPException(status_code=400, detail="Current password is incorrect")
        conn.execute(
            "UPDATE users SET password_hash = ?, updatedAt = ? WHERE id = ?",
            (hash_password(new_pwd), datetime.utcnow().isoformat(), current_user["id"])
        )
        conn.commit()
        return {"message": "Password changed successfully"}
    finally:
        conn.close()
