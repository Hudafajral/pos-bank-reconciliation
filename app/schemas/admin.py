from pydantic import BaseModel, EmailStr
from typing import Optional, Any, Dict, List

class CreateUserRequest(BaseModel):
    username: str
    password: str
    role: str = "USER"
    email: Optional[EmailStr] = None

class UserResponse(BaseModel):
    id: int
    username: str
    role: str
    email: Optional[EmailStr] = None
    is_active: bool

class ResetPasswordRequest(BaseModel):
    new_password: str

class SettingsResponse(BaseModel):
    tolerance: int
    payment_mode: str
    pdf_template_json: Dict[str, Any]

class SettingsUpdateRequest(BaseModel):
    tolerance: int
    payment_mode: str
    pdf_template_json: Dict[str, Any]

class AuditLogResponse(BaseModel):
    id: int
    user_id: Optional[int]
    action: str
    payload_json: Dict[str, Any]
    created_at: str
