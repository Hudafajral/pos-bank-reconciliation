"""
Taruh di root project (sejajar check.py), jalankan: python dump_all_payments.py
Dump SEMUA row CreditPayment dan CreditEntry, tanpa filter, biar kelihatan state aslinya.
"""
import app.db.base  # noqa: F401

from app.db.session import SessionLocal
from app.models.credit import CreditEntry, CreditPayment

db = SessionLocal()

print("=== SEMUA CreditEntry ===")
entries = db.query(CreditEntry).all()
for e in entries:
    print(f"id={e.id} nama={e.nama_debitur} nominal_awal={e.nominal_awal} sisa={e.sisa} "
          f"status={e.status} session_id_asal={e.session_id_asal} keterangan={e.keterangan!r}")

print()
print("=== SEMUA CreditPayment ===")
payments = db.query(CreditPayment).all()
for p in payments:
    print(f"id={p.id} credit_entry_id={p.credit_entry_id} session_id={p.session_id} "
          f"amount={p.amount} method={p.method} paid_at={p.paid_at} note={p.note!r}")

db.close()