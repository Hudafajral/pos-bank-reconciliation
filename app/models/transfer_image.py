from sqlalchemy import Column, Integer, DateTime, ForeignKey, Text, Float
from sqlalchemy.sql import func
from app.db.base import Base

class TransferImage(Base):
    __tablename__ = "transfer_images"
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("sessions.id"), nullable=False)
    file_path = Column(Text, nullable=False)
    extracted_amount = Column(Integer, nullable=True)
    ocr_confidence = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

