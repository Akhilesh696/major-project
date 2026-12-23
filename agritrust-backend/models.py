from sqlalchemy import Column, String, Integer, Float, DateTime, Text
from sqlalchemy.sql import func
from database import Base


class Batch(Base):
    __tablename__ = "batches"

    id = Column(Integer, primary_key=True, index=True)
    batchId = Column(String, unique=True, index=True, nullable=False)
    cropType = Column(String, nullable=False)
    quantity = Column(Float, nullable=False)
    unit = Column(String, nullable=False, default="kg")
    harvestDate = Column(String, nullable=False)
    location = Column(String, nullable=False)
    farmerName = Column(String, nullable=True)
    farmerEmail = Column(String, nullable=True)

    # Image — stored locally during dev, replaced by IPFS later
    imageUrl = Column(String, nullable=True)

    # ML fields — null until ML service runs
    grade = Column(String, nullable=True)
    confidence = Column(Float, nullable=True)
    predictedPrice = Column(Float, nullable=True)

    # Blockchain/IPFS — null until integrations run
    ipfsHash = Column(String, nullable=True)
    blockchainTxHash = Column(String, nullable=True)
    qrCodeUrl = Column(String, nullable=True)

    status = Column(String, nullable=False, default="Processing")
    createdAt = Column(DateTime(timezone=True), server_default=func.now())
    updatedAt = Column(DateTime(timezone=True), onupdate=func.now())
