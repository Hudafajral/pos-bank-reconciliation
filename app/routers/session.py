from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from sqlalchemy.orm import Session
from datetime import datetime

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.models.session import ValidationSession
from app.models.pdf_report import PdfReport
from app.models.transfer_image import TransferImage
from app.models.cash_transaction import CashTransaction
from app.models.credit import CreditSummary, CreditDebtor
from app.models.validation_result import ValidationResult
from app.models.transfer_entry import TransferEntry
from app.services.transfer_parser import parse_bca_mutasi
from app.services.ocr_service import ocr_text_from_image


from app.schemas.session import (
    CreateSessionRequest, SessionResponse, PdfUploadResponse,
    CashTxRequest, ValidationRunResponse, SessionDetailResponse
)

from app.services.file_service import save_upload_to_dir, get_pdf_dir, get_transfers_dir
from app.services.pdf_service import extract_pdf_report
from app.services.ocr_service import ocr_amount_from_image
from app.services.validation_service import run_validation, compute_cash_physical, compute_transfer_sum
from app.services.audit_service import log_action

router = APIRouter(prefix="/sessions", tags=["sessions"])

@router.post("", response_model=SessionResponse)
def create_session(body: CreateSessionRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        rd = datetime.strptime(body.report_date, "%Y-%m-%d").date()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid date format (YYYY-MM-DD)")

    s = ValidationSession(user_id=user.id, report_date=rd, status="DRAFT")
    db.add(s)
    db.commit()
    db.refresh(s)
    log_action(db, user.id, "sessions.create", {"session_id": s.id, "report_date": body.report_date})
    return SessionResponse(id=s.id, report_date=str(s.report_date), status=s.status, created_at=str(s.created_at))

@router.get("", response_model=list[SessionResponse])
def list_sessions(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = db.query(ValidationSession).filter(ValidationSession.user_id == user.id).order_by(ValidationSession.id.desc())
    items = q.all()
    return [SessionResponse(id=x.id, report_date=str(x.report_date), status=x.status, created_at=str(x.created_at)) for x in items]

@router.post("/{session_id}/upload-pdf", response_model=PdfUploadResponse)
def upload_pdf(session_id: int, pdf: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    s = db.query(ValidationSession).filter(ValidationSession.id == session_id, ValidationSession.user_id == user.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")

    path = save_upload_to_dir(pdf, get_pdf_dir())
    totals, text, credit_rows = extract_pdf_report(db, path)

    pr = db.query(PdfReport).filter(PdfReport.session_id == session_id).first()
    if not pr:
        pr = PdfReport(session_id=session_id)
        db.add(pr)
    pr.file_path = path
    pr.totals_json = totals
    pr.extracted_text = text
    db.commit()

    # rebuild credit summaries for this session
    db.query(CreditDebtor).filter(CreditDebtor.credit_summary_id.in_(
        db.query(CreditSummary.id).filter(CreditSummary.session_id == session_id)
    )).delete(synchronize_session=False)
    db.query(CreditSummary).filter(CreditSummary.session_id == session_id).delete(synchronize_session=False)
    db.commit()

    for row in credit_rows:
        
        d = s.report_date
        
        cs = CreditSummary(session_id=session_id, date=d, total_amount=int(row.get("total_amount") or 0), note=row.get("note"))
        db.add(cs)
        db.commit()
        db.refresh(cs)
        for deb in (row.get("debtors") or []):
            cd = CreditDebtor(credit_summary_id=cs.id, name=deb.get("name") or "Unknown", amount=int(deb.get("amount") or 0), status="BELUM_LUNAS")
            db.add(cd)
        db.commit()

    s.status = "READY"
    db.commit()
    log_action(db, user.id, "sessions.upload_pdf", {"session_id": session_id, "pdf_path": path, "totals": totals})
    return PdfUploadResponse(totals=totals, extracted_text_preview=(text[:500] if text else ""))

@router.post("/{session_id}/upload-transfers")
def upload_transfers(session_id: int, files: list[UploadFile] = File(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    s = db.query(ValidationSession).filter(ValidationSession.id == session_id, ValidationSession.user_id == user.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")

    saved = []
    for f in files:
        path = save_upload_to_dir(f, get_transfers_dir())

        # OCR full text (penting untuk mutasi BCA yang banyak transaksi)
        text = ocr_text_from_image(path)
        # return {"ocr_preview": (text[:2500] if text else ""), "len": (len(text) if text else 0)}


        # parse jadi banyak transaksi
        entries = parse_bca_mutasi(text)

        # simpan gambar (1 file)
        ti = TransferImage(session_id=session_id, file_path=path)
        db.add(ti)
        db.commit()
        db.refresh(ti)

        created_entries = []
        for e in entries:
            te = TransferEntry(
                session_id=session_id,
                transfer_image_id=ti.id,
                tx_type=e.get("tx_type") or "CR",
                amount=int(e.get("amount") or 0),
                name=e.get("name"),
                note=e.get("note"),
            )
            db.add(te)
            db.flush()  # dapat id tanpa commit per row

            created_entries.append({
                "id": te.id,
                "type": te.tx_type,
                "amount": te.amount,
                "name": te.name,
                "note": te.note,
            })

        db.commit()

        saved.append({
            "image_id": ti.id,
            "path": ti.file_path,
            "entries": created_entries
        })

    log_action(db, user.id, "sessions.upload_transfers", {"session_id": session_id, "count": len(saved)})
    return {"items": saved}


@router.post("/{session_id}/cash-transactions")
def set_cash_transactions(session_id: int, body: CashTxRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    s = db.query(ValidationSession).filter(ValidationSession.id == session_id, ValidationSession.user_id == user.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")

    # replace all
    db.query(CashTransaction).filter(CashTransaction.session_id == session_id).delete()
    db.commit()

    for it in body.items:
        if it.type not in ("SAFE_IN", "DRAWER_OUT"):
            raise HTTPException(status_code=400, detail="type must be SAFE_IN / DRAWER_OUT")
        if it.amount < 0:
            raise HTTPException(status_code=400, detail="amount must be >= 0")
        ct = CashTransaction(session_id=session_id, type=it.type, amount=it.amount, note=it.note)
        db.add(ct)
    db.commit()

    log_action(db, user.id, "sessions.cash_transactions", {"session_id": session_id, "count": len(body.items)})
    return {"message": "ok"}

@router.post("/{session_id}/run-validation", response_model=ValidationRunResponse)
def run_validation_endpoint(session_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    s = db.query(ValidationSession).filter(ValidationSession.id == session_id, ValidationSession.user_id == user.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    vr = run_validation(db, session_id)
    s.status = "VALIDATED"
    db.commit()

    log_action(db, user.id, "sessions.run_validation", {"session_id": session_id, "is_valid": vr.is_valid})
    return ValidationRunResponse(
        debit_pdf=vr.debit_pdf,
        debit_ss=vr.debit_ss,
        tunai_pdf=vr.tunai_pdf,
        tunai_input_net=vr.tunai_input_net,  # sementara masih boleh
        debit_diff=vr.debit_diff,
        tunai_diff=vr.tunai_diff,
        is_valid=vr.is_valid
    )
@router.get("/{session_id}", response_model=SessionDetailResponse)
def session_detail(session_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    s = db.query(ValidationSession).filter(ValidationSession.id == session_id, ValidationSession.user_id == user.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")

    pdf = db.query(PdfReport).filter(PdfReport.session_id == session_id).first()
    vr = db.query(ValidationResult).filter(ValidationResult.session_id == session_id).first()

    transfer_sum = compute_transfer_sum(db, session_id)
    cash_physical = compute_cash_physical(db, session_id)

    session_resp = SessionResponse(id=s.id, report_date=str(s.report_date), status=s.status, created_at=str(s.created_at))
    vresp = None
    if vr:
        vresp = ValidationRunResponse(
            debit_pdf=vr.debit_pdf, debit_ss=vr.debit_ss,
            tunai_pdf=vr.tunai_pdf, tunai_input_net=vr.tunai_input_net,
            debit_diff=vr.debit_diff, tunai_diff=vr.tunai_diff,
            is_valid=vr.is_valid
        )

    return SessionDetailResponse(
    session=session_resp,
    pdf_totals=(pdf.totals_json if pdf else None),
    transfer_sum=transfer_sum,
    cash_net=cash_physical,
    validation=vresp
)

    return {"OK_NEW_HANDLER": True, "items": saved}
