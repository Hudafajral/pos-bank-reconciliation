from app.db.session import SessionLocal
from app.models.user import User

db = SessionLocal()
users = db.query(User).all()

if not users:
    print("!! Tidak ada user sama sekali di database.")
else:
    for u in users:
        print(f"username={u.username!r} | is_active={u.is_active} | hash_prefix={u.password_hash[:10]!r}")