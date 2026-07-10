"""
Jalankan file ini di project kamu (taruh di root, sejajar dengan check.py),
sesuaikan SESSION_ID, lalu jalankan: python debug_credit_payment.py
"""
import app.db.base  # noqa: F401 -- WAJIB di-import PALING DULUAN.
# Ini memicu urutan loading model yang benar (Base didefinisikan dulu,
# baru semua model termasuk credit.py di-import ulang lewat registry-nya),
# jadi ngehindarin circular import kalau kita import app.models.credit
# secara langsung sebagai modul pertama.

from app.db.session import SessionLocal
from app.models.credit import CreditEntry, CreditPayment

SESSION_ID = 1  # <-- ganti sesuai session_id yang lagi divalidasi

db = SessionLocal()

print("=== CreditPayment untuk session_id ini ===")
payments = db.query(CreditPayment).filter(CreditPayment.session_id == SESSION_ID).all()
for p in payments:
    entry = db.query(CreditEntry).filter(CreditEntry.id == p.credit_entry_id).first()
    nama = entry.nama_debitur if entry else "???"
    print(f"payment_id={p.id} entry_id={p.credit_entry_id} nama={nama} amount={p.amount} method={p.method} paid_at={p.paid_at}")

print()
print("=== Total ===")
total = sum(p.amount for p in payments)
print(f"Total CreditPayment session_id={SESSION_ID}: {total}")

db.close()