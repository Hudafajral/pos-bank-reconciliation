from sqlalchemy import Column, Integer, String, Date, DateTime, ForeignKey
from sqlalchemy.sql import func
from app.db.base import Base

class ValidationSession(Base):
    __tablename__ = "sessions"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    report_date = Column(Date, nullable=False)
    status = Column(String(30), default="DRAFT")  # DRAFT/READY/VALIDATED
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

