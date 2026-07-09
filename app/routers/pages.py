"""
Router untuk menyajikan halaman HTML (Jinja2 templates).

PENTING: Router ini TIDAK berisi business logic apa pun.
Semua data diambil oleh JavaScript di sisi client dengan memanggil
endpoint API yang sudah ada di app/routers/auth.py, session.py,
credit.py, admin.py. Router ini hanya bertugas merender "shell" HTML.
"""
from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates

from app.core.config import settings

router = APIRouter(tags=["pages"])
templates = Jinja2Templates(directory="app/templates")


@router.get("/login")
def page_login(request: Request):
    return templates.TemplateResponse(
        "login.html", {"request": request, "app_name": settings.APP_NAME}
    )


@router.get("/dashboard")
def page_dashboard(request: Request):
    return templates.TemplateResponse(
        "dashboard.html", {"request": request, "app_name": settings.APP_NAME}
    )


@router.get("/sessions-ui/{session_id}")
def page_session_detail(request: Request, session_id: int):
    return templates.TemplateResponse(
        "session_detail.html",
        {"request": request, "app_name": settings.APP_NAME, "session_id": session_id},
    )


@router.get("/admin/users")
def page_admin_users(request: Request):
    return templates.TemplateResponse(
        "admin_users.html", {"request": request, "app_name": settings.APP_NAME}
    )


@router.get("/admin/settings")
def page_admin_settings(request: Request):
    return templates.TemplateResponse(
        "admin_settings.html", {"request": request, "app_name": settings.APP_NAME}
    )


@router.get("/admin/audit")
def page_admin_audit(request: Request):
    return templates.TemplateResponse(
        "admin_audit.html", {"request": request, "app_name": settings.APP_NAME}
    )

@router.get("/register")
def page_register(request: Request):
    return templates.TemplateResponse(
        "register.html", {"request": request, "app_name": settings.APP_NAME}
    )
 
@router.get("/credits-ui")
def page_credits_detail(request: Request):
    return templates.TemplateResponse(
        "credits.html", {"request": request, "app_name": settings.APP_NAME}
    )