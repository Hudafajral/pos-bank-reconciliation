# from fastapi import APIRouter, Depends, HTTPException
# from sqlalchemy.orm import Session
# from datetime import datetime

# from app.core.deps import get_current_user
# from app.db.session import get_db
# from app.models.user import User
# from app.models.credit import CreditSummary, CreditDebtor, CreditPayment
# from app.schemas.credit import (
#     CreditSummaryResponse, CreditDebtorResponse,
#     PayDebtorRequest, PayDebtorResponse
# )
# from app.services.audit_service import log_action

# router = APIRouter(prefix="/credits", tags=["credits"])

# @router.get("/by-date", response_model=list[CreditSummaryResponse])
# def credits_by_date(session_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
#     items = db.query(CreditSummary).filter(CreditSummary.session_id == session_id).order_by(CreditSummary.date.asc()).all()
#     return [CreditSummaryResponse(id=x.id, date=str(x.date), total_amount=x.total_amount, note=x.note) for x in items]

# @router.get("/{credit_summary_id}/debtors", response_model=list[CreditDebtorResponse])
# def credit_debtors(credit_summary_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
#     cs = db.query(CreditSummary).filter(CreditSummary.id == credit_summary_id).first()
#     if not cs:
#         raise HTTPException(status_code=404, detail="Credit summary not found")

#     items = db.query(CreditDebtor).filter(CreditDebtor.credit_summary_id == credit_summary_id).order_by(CreditDebtor.id.asc()).all()
#     return [CreditDebtorResponse(id=x.id, name=x.name, amount=x.amount, status=x.status) for x in items]

# @router.post("/debtors/{debtor_id}/pay", response_model=PayDebtorResponse)
# def pay_debtor(debtor_id: int, body: PayDebtorRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
#     d = db.query(CreditDebtor).filter(CreditDebtor.id == debtor_id).first()
#     if not d:
#         raise HTTPException(status_code=404, detail="Debtor not found")
#     if body.method not in ("CASH", "DEBIT"):
#         raise HTTPException(status_code=400, detail="method must be CASH/DEBIT")
#     if body.amount <= 0:
#         raise HTTPException(status_code=400, detail="amount must be > 0")

#     try:
#         paid_at = datetime.fromisoformat(body.paid_at.replace("Z", "+00:00"))
#     except Exception:
#         raise HTTPException(status_code=400, detail="paid_at must be ISO datetime")

#     p = CreditPayment(debtor_id=debtor_id, paid_at=paid_at, method=body.method, amount=body.amount)
#     db.add(p)

#     # MVP: default lunas penuh jika bayar >= amount
#     if body.amount >= d.amount:
#         d.status = "LUNAS"
#     db.commit()

#     log_action(db, user.id, "credits.pay", {"debtor_id": debtor_id, "method": body.method, "amount": body.amount})
#     return PayDebtorResponse(debtor_id=debtor_id, status=d.status)

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from datetime import datetime

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.models.credit import CreditEntry, CreditPayment
from app.schemas.credit import (
    CreditEntryOut, CreditEntryDetailOut, CreditSummaryOut,
    CreditEntryUpdate, PayManualRequest, PayManualResponse,
)
from app.services.credit_service import bayar_manual
from app.routers.session import run_validation_endpoint # Import endpoint validasi
from app.services.audit_service import log_action

router = APIRouter(prefix="/credits", tags=["credits"])


@router.get("/summary", response_model=CreditSummaryOut)
def get_summary(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    outstanding = db.query(CreditEntry).filter(
        CreditEntry.status.in_(["OUTSTANDING", "PARTIAL"])
    ).all()

    total = sum(e.sisa for e in outstanding) if outstanding else 0

    return CreditSummaryOut(
        total_outstanding=total,
        jumlah_item_outstanding=len(outstanding),
    )


@router.get("/", response_model=list[CreditEntryOut])
def list_entries(
    status: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = db.query(CreditEntry)
    if status:
        query = query.filter(CreditEntry.status == status)
    return query.order_by(CreditEntry.tanggal_dibuat.desc()).all()


@router.get("/{entry_id}", response_model=CreditEntryDetailOut)
def get_entry_detail(entry_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    entry = db.query(CreditEntry).filter(CreditEntry.id == entry_id).first()
    if not entry:
        raise HTTPException(status_code=404, detail="Credit entry not found")

    payments = db.query(CreditPayment).filter(
        CreditPayment.credit_entry_id == entry_id
    ).order_by(CreditPayment.paid_at.asc()).all()

    return CreditEntryDetailOut(
        **CreditEntryOut.model_validate(entry).model_dump(),
        payments=payments,
    )


@router.patch("/{entry_id}", response_model=CreditEntryOut)
def update_entry(
    entry_id: int, body: CreditEntryUpdate,
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    entry = db.query(CreditEntry).filter(CreditEntry.id == entry_id).first()
    if not entry:
        raise HTTPException(status_code=404, detail="Credit entry not found")

    if body.nama_debitur is not None:
        entry.nama_debitur = body.nama_debitur
    if body.keterangan is not None:
        entry.keterangan = body.keterangan

    db.commit()
    db.refresh(entry)

    log_action(db, user.id, "credits.update", {"entry_id": entry_id})
    return entry


@router.post("/{entry_id}/pay-manual", response_model=PayManualResponse)
def pay_manual(
    entry_id: int, body: PayManualRequest,
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    try:
        paid_at = datetime.fromisoformat(body.paid_at.replace("Z", "+00:00"))
    except Exception:
        raise HTTPException(status_code=400, detail="paid_at must be ISO datetime")

    result = bayar_manual(
        db=db,
        entry_id=entry_id,
        amount=body.amount,
        paid_at=paid_at,
        note=body.note,
        method=body.method,
        payment_session_id=body.session_id,
    )
   
    if result is None:
        raise HTTPException(status_code=404, detail="Credit entry not found")
    if result == "ALREADY_LUNAS":
        raise HTTPException(status_code=400, detail="Entry ini sudah lunas")
    if result == "AMOUNT_EXCEEDS_SISA":
        raise HTTPException(status_code=400, detail="Jumlah bayar melebihi sisa piutang")
    
    # run_validation_endpoint(result.session_id_asal, db, user)

    log_action(db, user.id, "credits.pay_manual", {
        "entry_id": entry_id, "amount": body.amount, "note": body.note,
    })

    return PayManualResponse(
        credit_entry_id=result.id,
        sisa=result.sisa,
        status=result.status,
    )


@router.get("/by-session/{session_id}", response_model=list[CreditEntryOut])
def entries_by_session(
    session_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    """Buat card SV Credit di halaman sesi — tampilkan entry yang asal atau kena auto-match dari sesi ini."""
    entries = (
        db.query(CreditEntry)
        .filter(CreditEntry.session_id_asal == session_id)
        .all()
    )

    matched_ids = (
        db.query(CreditPayment.credit_entry_id)
        .filter(CreditPayment.session_id == session_id, CreditPayment.method == "AUTO_MATCH")
        .all()
    )
    matched_ids = [m[0] for m in matched_ids]

    if matched_ids:
        extra = db.query(CreditEntry).filter(CreditEntry.id.in_(matched_ids)).all()
        existing_ids = {e.id for e in entries}
        entries += [e for e in extra if e.id not in existing_ids]

    return entries