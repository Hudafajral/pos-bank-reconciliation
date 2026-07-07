from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from datetime import datetime

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.models.credit import CreditSummary, CreditDebtor, CreditPayment
from app.schemas.credit import (
    CreditSummaryResponse, CreditDebtorResponse,
    PayDebtorRequest, PayDebtorResponse
)
from app.services.audit_service import log_action

router = APIRouter(prefix="/credits", tags=["credits"])

@router.get("/by-date", response_model=list[CreditSummaryResponse])
def credits_by_date(session_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    items = db.query(CreditSummary).filter(CreditSummary.session_id == session_id).order_by(CreditSummary.date.asc()).all()
    return [CreditSummaryResponse(id=x.id, date=str(x.date), total_amount=x.total_amount, note=x.note) for x in items]

@router.get("/{credit_summary_id}/debtors", response_model=list[CreditDebtorResponse])
def credit_debtors(credit_summary_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cs = db.query(CreditSummary).filter(CreditSummary.id == credit_summary_id).first()
    if not cs:
        raise HTTPException(status_code=404, detail="Credit summary not found")

    items = db.query(CreditDebtor).filter(CreditDebtor.credit_summary_id == credit_summary_id).order_by(CreditDebtor.id.asc()).all()
    return [CreditDebtorResponse(id=x.id, name=x.name, amount=x.amount, status=x.status) for x in items]

@router.post("/debtors/{debtor_id}/pay", response_model=PayDebtorResponse)
def pay_debtor(debtor_id: int, body: PayDebtorRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    d = db.query(CreditDebtor).filter(CreditDebtor.id == debtor_id).first()
    if not d:
        raise HTTPException(status_code=404, detail="Debtor not found")
    if body.method not in ("CASH", "DEBIT"):
        raise HTTPException(status_code=400, detail="method must be CASH/DEBIT")
    if body.amount <= 0:
        raise HTTPException(status_code=400, detail="amount must be > 0")

    try:
        paid_at = datetime.fromisoformat(body.paid_at.replace("Z", "+00:00"))
    except Exception:
        raise HTTPException(status_code=400, detail="paid_at must be ISO datetime")

    p = CreditPayment(debtor_id=debtor_id, paid_at=paid_at, method=body.method, amount=body.amount)
    db.add(p)

    # MVP: default lunas penuh jika bayar >= amount
    if body.amount >= d.amount:
        d.status = "LUNAS"
    db.commit()

    log_action(db, user.id, "credits.pay", {"debtor_id": debtor_id, "method": body.method, "amount": body.amount})
    return PayDebtorResponse(debtor_id=debtor_id, status=d.status)
