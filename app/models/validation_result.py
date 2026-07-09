from sqlalchemy import Column, Integer, DateTime, ForeignKey, Boolean
from sqlalchemy.sql import func
from app.db.base import Base

class ValidationResult(Base):
    __tablename__ = "validation_results"
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("sessions.id"), unique=True, nullable=False)

    debit_pdf = Column(Integer, nullable=False, default=0)
    debit_ss = Column(Integer, nullable=False, default=0)
    tunai_pdf = Column(Integer, nullable=False, default=0)
    tunai_input_net = Column(Integer, nullable=False, default=0)

    debit_diff = Column(Integer, nullable=False, default=0)
    tunai_diff = Column(Integer, nullable=False, default=0)
    is_valid = Column(Boolean, default=False)

    debit_diff_setelah_piutang = Column(Integer, nullable=False, default=0)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)