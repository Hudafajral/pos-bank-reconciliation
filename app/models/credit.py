# from sqlalchemy import Column, Integer, DateTime, ForeignKey, String, Date
# from sqlalchemy.sql import func
# from app.db.base import Base

# class CreditSummary(Base):
#     __tablename__ = "credit_summaries"
#     id = Column(Integer, primary_key=True, index=True)
#     session_id = Column(Integer, ForeignKey("sessions.id"), nullable=False)
#     date = Column(Date, nullable=False)
#     total_amount = Column(Integer, nullable=False, default=0)
#     note = Column(String(255), nullable=True)
#     created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

# class CreditDebtor(Base):
#     __tablename__ = "credit_debtors"
#     id = Column(Integer, primary_key=True, index=True)
#     credit_summary_id = Column(Integer, ForeignKey("credit_summaries.id"), nullable=False)
#     name = Column(String(255), nullable=False)
#     amount = Column(Integer, nullable=False, default=0)
#     status = Column(String(20), default="BELUM_LUNAS")  # BELUM_LUNAS / LUNAS
#     created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

# class CreditPayment(Base):
#     __tablename__ = "credit_payments"
#     id = Column(Integer, primary_key=True, index=True)
#     debtor_id = Column(Integer, ForeignKey("credit_debtors.id"), nullable=False)
#     paid_at = Column(DateTime(timezone=True), nullable=False)
#     method = Column(String(10), nullable=False)  # CASH / DEBIT
#     amount = Column(Integer, nullable=False, default=0)
#     created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

from sqlalchemy import Column, Integer, DateTime, ForeignKey, String
from sqlalchemy.sql import func
from app.db.base import Base


class CreditEntry(Base):
    __tablename__ = "credit_entries"

    id = Column(Integer, primary_key=True, index=True)

    nama_debitur = Column(String(255), nullable=True)  # opsional, bisa diisi belakangan

    nominal_awal = Column(Integer, nullable=False)
    sisa = Column(Integer, nullable=False)

    status = Column(String(20), nullable=False, default="OUTSTANDING")
    # OUTSTANDING / PARTIAL / LUNAS

    session_id_asal = Column(Integer, ForeignKey("sessions.id"), nullable=False)

    tanggal_dibuat = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    tanggal_lunas = Column(DateTime(timezone=True), nullable=True)

    keterangan = Column(String(255), nullable=True)


class CreditPayment(Base):
    __tablename__ = "credit_payments"

    id = Column(Integer, primary_key=True, index=True)
    credit_entry_id = Column(Integer, ForeignKey("credit_entries.id"), nullable=False)

    session_id = Column(Integer, ForeignKey("sessions.id"), nullable=True)  # null kalau manual tanpa sesi

    amount = Column(Integer, nullable=False)
    method = Column(String(20), nullable=False)  # AUTO_MATCH / MANUAL

    paid_at = Column(DateTime(timezone=True), nullable=False)
    note = Column(String(255), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)