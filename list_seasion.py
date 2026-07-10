"""
Taruh di root project (sejajar check.py), jalankan: python list_sessions.py
Buat lihat semua session yang ada beserta id-nya.
"""
import app.db.base  # noqa: F401

from app.db.session import SessionLocal
from app.models.session import ValidationSession

db = SessionLocal()

sessions = db.query(ValidationSession).all()
for s in sessions:
    # print semua kolom yang ada, apa adanya
    print(vars(s))

db.close()