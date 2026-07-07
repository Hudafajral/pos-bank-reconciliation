from sqlalchemy.orm import Session
from app.models.settings import Settings as AppSettings

def get_settings(db: Session) -> AppSettings:
    s = db.query(AppSettings).first()
    if not s:
        s = AppSettings(tolerance=0, payment_mode="A", pdf_template_json={})
        db.add(s)
        db.commit()
        db.refresh(s)
    return s
