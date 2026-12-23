from pydantic import BaseModel, EmailStr, Field, field_validator
from typing import Optional, Literal
from datetime import datetime


# ─── Authentication Schemas ──────────────────────────────────────────────────

def _normalize_email(v: str) -> str:
    cleaned = (v or "").strip().lower()
    if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
        raise ValueError("Please enter a valid email address")
    return cleaned


class UserRegister(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=256)
    role: Literal['farmer', 'buyer'] = 'farmer'
    location: Optional[str] = None

    @field_validator("email", mode="before")
    @classmethod
    def clean_email(cls, v: str) -> str:
        return (v or "").strip().lower()

    @field_validator("name", mode="before")
    @classmethod
    def clean_name(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if len(cleaned) < 2:
            raise ValueError("Name must be at least 2 characters")
        return cleaned


class AdminUserCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=256)
    role: Literal['farmer', 'buyer', 'inspector', 'transporter', 'warehouse', 'admin'] = 'inspector'
    location: Optional[str] = None

    @field_validator("email", mode="before")
    @classmethod
    def clean_email(cls, v: str) -> str:
        return (v or "").strip().lower()


class UserLogin(BaseModel):
    email: str
    password: str = Field(..., min_length=1, max_length=256)

    @field_validator("email", mode="before")
    @classmethod
    def clean_login_email(cls, v: str) -> str:
        return _normalize_email(v)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=256)
    new_password: str = Field(..., min_length=6, max_length=256)


class UserResponse(BaseModel):
    id: int
    name: str
    email: str
    role: str
    location: Optional[str] = None
    status: str = 'active'
    createdAt: Optional[str] = None


class AuthResponse(BaseModel):
    user: UserResponse
    token: str
    token_type: str = "bearer"


# ─── Batch Schemas ────────────────────────────────────────────────────────────


class BatchBase(BaseModel):
    cropType: str
    quantity: float
    unit: str = "kg"
    harvestDate: str
    location: str
    farmerName: Optional[str] = None
    farmerEmail: Optional[str] = None


class BatchCreate(BatchBase):
    pass


class BatchResponse(BaseModel):
    id: int
    batchId: str
    cropType: str
    quantity: float
    unit: str
    harvestDate: str
    location: str
    farmerName: Optional[str] = None
    farmerEmail: Optional[str] = None
    imageUrl: Optional[str] = None
    grade: Optional[str] = None
    confidence: Optional[float] = None
    predictedPrice: Optional[float] = None
    ipfsHash: Optional[str] = None
    blockchainTxHash: Optional[str] = None
    qrCodeUrl: Optional[str] = None
    status: str
    createdAt: Optional[datetime] = None
    updatedAt: Optional[datetime] = None

    model_config = {"from_attributes": True}


class BatchListResponse(BaseModel):
    batches: list[BatchResponse]
    total: int


# ─── Order Schemas ────────────────────────────────────────────────────────────

class OrderCreate(BaseModel):
    batchId: str
    quantity: float  # frontend sends quantity; backend re-validates against batch


class OrderResponse(BaseModel):
    id: int
    orderId: str
    batchId: str
    buyerId: int
    buyerEmail: str
    farmerEmail: Optional[str] = None
    cropType: str
    quantity: float
    unit: str
    pricePerUnit: float
    totalAmount: float
    status: str
    createdAt: Optional[str] = None
    updatedAt: Optional[str] = None

    model_config = {"from_attributes": True}


class OrderListResponse(BaseModel):
    orders: list[OrderResponse]
    total: int

