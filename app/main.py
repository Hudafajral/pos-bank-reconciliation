from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.core.logging import setup_logging
from app.db.init_db import bootstrap
from app.routers import auth, admin, session, credit, pages

setup_logging()
bootstrap()

app = FastAPI(title=settings.APP_NAME)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- API routers (business logic, TIDAK diubah) ---
app.include_router(auth.router)
app.include_router(session.router)
app.include_router(credit.router)
app.include_router(admin.router)

# --- Frontend: static assets & halaman HTML ---
app.mount("/static", StaticFiles(directory="app/static"), name="static")
app.include_router(pages.router)


@app.get("/")
def root():
    return {"name": settings.APP_NAME, "env": settings.ENV, "status": "ok"}


@app.on_event("startup")
def on_startup():
    bootstrap()
