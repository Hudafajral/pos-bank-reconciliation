from sqlalchemy import Column, Integer, DateTime, ForeignKey, Text
from sqlalchemy.sql import func
from sqlalchemy.types import JSON
from app.db.base import Base

class PdfReport(Base):
    __tablename__ = "pdf_reports"
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("sessions.id"), unique=True, nullable=False)
    totals_json = Column(JSON, nullable=False, default=dict)
    extracted_text = Column(Text, nullable=True)
    file_path = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

