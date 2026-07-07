from sqlalchemy.orm import Session
from app.models.audit import AuditLog

def log_action(db: Session, user_id: int | None, action: str, payload: dict | None = None):
    a = AuditLog(user_id=user_id, action=action, payload_json=payload or {})
    db.add(a)
    db.commit()
