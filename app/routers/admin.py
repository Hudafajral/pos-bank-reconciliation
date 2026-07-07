from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.deps import require_admin
from app.db.session import get_db
from app.models.user import User
from app.models.settings import Settings as AppSettings
from app.models.audit import AuditLog
from app.core.security import hash_password
from app.schemas.admin import (
    CreateUserRequest, UserResponse,
    ResetPasswordRequest, SettingsResponse, SettingsUpdateRequest,
    AuditLogResponse
)
from app.services.audit_service import log_action

router = APIRouter(prefix="/admin", tags=["admin"])

@router.post("/users", response_model=UserResponse)
def create_user(body: CreateUserRequest, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    exists = db.query(User).filter(User.username == body.username).first()
    if exists:
        raise HTTPException(status_code=400, detail="Username already exists")

    u = User(
        username=body.username,
        email=body.email,
        role=body.role,
        password_hash=hash_password(body.password),
        is_active=True
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    log_action(db, admin.id, "admin.create_user", {"user_id": u.id, "username": u.username, "role": u.role})
    return UserResponse(id=u.id, username=u.username, role=u.role, email=u.email, is_active=u.is_active)

@router.patch("/users/{user_id}/disable", response_model=UserResponse)
def disable_user(user_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    u.is_active = False
    db.commit()
    log_action(db, admin.id, "admin.disable_user", {"user_id": u.id})
    return UserResponse(id=u.id, username=u.username, role=u.role, email=u.email, is_active=u.is_active)

@router.post("/users/{user_id}/reset-password")
def reset_password(user_id: int, body: ResetPasswordRequest, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    u.password_hash = hash_password(body.new_password)
    db.commit()
    log_action(db, admin.id, "admin.reset_password", {"user_id": u.id})
    return {"message": "ok"}

@router.get("/users", response_model=list[UserResponse])
def list_users(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    users = db.query(User).order_by(User.id.desc()).all()
    return [UserResponse(id=u.id, username=u.username, role=u.role, email=u.email, is_active=u.is_active) for u in users]

@router.get("/settings", response_model=SettingsResponse)
def get_settings(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    s = db.query(AppSettings).first()
    if not s:
        s = AppSettings(tolerance=0, payment_mode="A", pdf_template_json={})
        db.add(s)
        db.commit()
        db.refresh(s)
    return SettingsResponse(tolerance=s.tolerance, payment_mode=s.payment_mode, pdf_template_json=s.pdf_template_json)

@router.put("/settings", response_model=SettingsResponse)
def update_settings(body: SettingsUpdateRequest, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    s = db.query(AppSettings).first()
    if not s:
        s = AppSettings(tolerance=0, payment_mode="A", pdf_template_json={})
        db.add(s)
    s.tolerance = body.tolerance
    s.payment_mode = body.payment_mode
    s.pdf_template_json = body.pdf_template_json
    db.commit()
    db.refresh(s)
    log_action(db, admin.id, "admin.update_settings", {"tolerance": s.tolerance, "payment_mode": s.payment_mode})
    return SettingsResponse(tolerance=s.tolerance, payment_mode=s.payment_mode, pdf_template_json=s.pdf_template_json)

@router.get("/audit", response_model=list[AuditLogResponse])
def audit(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    logs = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(200).all()
    return [
        AuditLogResponse(
            id=l.id, user_id=l.user_id, action=l.action,
            payload_json=l.payload_json or {}, created_at=str(l.created_at)
        ) for l in logs
    ]
