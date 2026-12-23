"""
Multilingual AI Assistant API Router (English, Kannada, Hindi).
"""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from database import get_connection
from routers.auth import get_current_user
from services.ai_assistant import SUPPORTED_LANGUAGES, ask_multilingual_assistant

router = APIRouter(prefix="/api/assistant", tags=["Multilingual AI Assistant"])


class AssistantChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=1000)
    language: str = Field(default="en")
    farmerLat: float = Field(default=13.1367, ge=-90, le=90)
    farmerLng: float = Field(default=78.1291, ge=-180, le=180)
    quantityKg: float = Field(default=500.0, gt=0)


@router.get("/languages")
def get_supported_languages():
    """List supported assistant languages (English, Kannada, Hindi)."""
    return {"languages": list(SUPPORTED_LANGUAGES.values())}


@router.post("/chat")
def assistant_chat(
    payload: AssistantChatRequest,
    current_user: dict = Depends(get_current_user),
):
    """Answer agricultural supply chain, market, and traceability questions in EN, KN, or HI."""
    if payload.language not in SUPPORTED_LANGUAGES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported language '{payload.language}'. Supported: {', '.join(SUPPORTED_LANGUAGES.keys())}",
        )
    return ask_multilingual_assistant(
        question=payload.question,
        language=payload.language,
        user_id=current_user.get("id"),
        farmer_lat=payload.farmerLat,
        farmer_lng=payload.farmerLng,
        quantity_kg=payload.quantityKg,
    )


@router.get("/history")
def assistant_history(
    limit: int = 20,
    current_user: dict = Depends(get_current_user),
):
    """Get the authenticated user's recent assistant interactions."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT id, language, question, intent, answer, createdAt
            FROM ai_assistant_history
            WHERE userId = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (current_user.get("id"), min(max(limit, 1), 100)),
        ).fetchall()
        return {"history": [dict(r) for r in rows]}
    finally:
        conn.close()
