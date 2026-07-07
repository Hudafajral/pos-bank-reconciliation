from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.config import settings
from app.core.security import verify_password, create_access_token, hash_password
from app.schemas.auth import LoginRequest, TokenResponse, MeResponse, RegisterRequest
from app.models.user import User
from app.core.deps import get_current_user
from app.services.audit_service import log_action

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=MeResponse)
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    existing_username = db.query(User).filter(User.username == body.username).first()
    if existing_username:
        raise HTTPException(status_code=400, detail="Username sudah dipakai")

    existing_email = db.query(User).filter(User.email == body.email).first()
    if existing_email:
        raise HTTPException(status_code=400, detail="Email sudah dipakai")

    user = User(
        username=body.username,
        email=body.email,
        password_hash=hash_password(body.password),
        is_active=True,
        role="user",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    return MeResponse(
        id=user.id, username=user.username, email=user.email,
        role=user.role, is_active=user.is_active
    )


@router.post("/login", response_model=TokenResponse)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.username == form_data.username).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not verify_password(form_data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = create_access_token(
        subject=user.username,
        secret_key=settings.SECRET_KEY,
        expires_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        extra={"role": user.role}
    )

    log_action(db, user.id, "auth.login", {"username": user.username})

    return TokenResponse(
        access_token=token,
        token_type="bearer"
    )


@router.post("/logout")
def logout(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # no-op server side (JWT stateless)
    log_action(db, user.id, "auth.logout", {"username": user.username})
    return {"message": "ok"}


@router.get("/me", response_model=MeResponse)
def me(user: User = Depends(get_current_user)):
    return MeResponse(
        id=user.id, username=user.username, email=user.email,
        role=user.role, is_active=user.is_active
    )