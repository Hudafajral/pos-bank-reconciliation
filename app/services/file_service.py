import os
import uuid
from fastapi import UploadFile
from app.core.config import settings

def save_upload_to_dir(upload: UploadFile, target_dir: str) -> str:
    os.makedirs(target_dir, exist_ok=True)
    ext = os.path.splitext(upload.filename or "")[1] or ".bin"
    filename = f"{uuid.uuid4().hex}{ext}"
    path = os.path.join(target_dir, filename)

    with open(path, "wb") as f:
        f.write(upload.file.read())
    return path

def get_pdf_dir() -> str:
    return settings.PDF_DIR

def get_transfers_dir() -> str:
    return settings.TRANSFERS_DIR
