from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, func
from app.db.base import Base


class TransferEntry(Base):
    __tablename__ = "transfer_entries"

    id = Column(Integer, primary_key=True, index=True)

    # mengikuti session yang sama
    session_id = Column(Integer, ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False, index=True)

    # gambar sumbernya (1 screenshot bisa banyak entry)
    transfer_image_id = Column(Integer, ForeignKey("transfer_images.id", ondelete="CASCADE"), nullable=False, index=True)

    # CR / DB
    tx_type = Column(String(8), nullable=False, default="CR")

    # rupiah integer
    amount = Column(Integer, nullable=False, default=0)

    # opsional untuk kebutuhan credit
    name = Column(String(120), nullable=True)
    note = Column(String(255), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    tx_date = Column(DateTime, nullable=True)  # <-- TAMBAHKAN BARIS INI
