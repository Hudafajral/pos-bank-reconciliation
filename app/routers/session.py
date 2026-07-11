from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from sqlalchemy.orm import Session
from datetime import datetime
from sqlalchemy import func
from sqlalchemy import text as table_text

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.models.session import ValidationSession
from app.models.pdf_report import PdfReport
from app.models.transfer_image import TransferImage
from app.models.cash_transaction import CashTransaction
from app.models.credit import CreditEntry, CreditPayment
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
from app.services.validation_service import run_validation, compute_cash_physical, compute_transfer_sum
from app.services.audit_service import log_action
from typing import Literal

from pydantic import BaseModel, Field

router = APIRouter(prefix="/sessions", tags=["sessions"])

class ManualAdjustmentRequest(BaseModel):
    adjustment_type: Literal["DEBIT", "CASH"]

    mode: Literal[
        "NOMINAL",
        "CREDIT_ENTRY",
        "CREDIT_ENTRIES",
    ]

    amount: int = Field(gt=0)

    # Tetap digunakan oleh adjust DEBIT lama.
    credit_entry_id: int | None = None

    # Digunakan untuk pembayaran CASH ke beberapa piutang.
    credit_entry_ids: list[int] = Field(default_factory=list)

    note: str = Field(min_length=1, max_length=255)

def clean_money_value(val):
    if isinstance(val, (int, float)):
        return int(val)
    return int(str(val).replace('.', '').replace(',', '').strip())

def get_remaining_cash_surplus(
    db: Session,
    session_id: int,
) -> int:
    pdf_report = (
        db.query(PdfReport)
        .filter(PdfReport.session_id == session_id)
        .first()
    )

    totals = (
        pdf_report.totals_json
        if pdf_report and pdf_report.totals_json
        else {}
    )

    tunai_pdf = int(
        totals.get("total_tunai_pdf") or 0
    )

    # Uang kas fisik dari SAFE_IN dan DRAWER_OUT.
    cash_physical = compute_cash_physical(
        db,
        session_id,
    )

    raw_cash_difference = (
        cash_physical - tunai_pdf
    )

    # Pembayaran utang CASH yang sudah pernah dialokasikan
    # pada sesi ini.
    total_cash_payments = int(
        (
            db.query(
                func.coalesce(
                    func.sum(CreditPayment.amount),
                    0,
                )
            )
            .filter(
                CreditPayment.session_id == session_id,
                CreditPayment.method == "CASH",
            )
            .scalar()
        )
        or 0
    )

    # Penyesuaian nominal CASH biasa.
    total_manual_adjustments = int(
        (
            db.query(
                func.coalesce(
                    func.sum(CashTransaction.amount),
                    0,
                )
            )
            .filter(
                CashTransaction.session_id == session_id,
                CashTransaction.type == "MANUAL_CASH",
            )
            .scalar()
        )
        or 0
    )

    remaining = (
        raw_cash_difference
        - total_cash_payments
        - total_manual_adjustments
    )

    return max(int(remaining), 0)


@router.post("", response_model=SessionResponse)
def create_session(body: CreateSessionRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        rd = datetime.strptime(body.report_date, "%Y-%m-%d").date()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid date format (YYYY-MM-DD)")

    s = ValidationSession(user_id=user.id, report_date=rd, status="DRAFT", created_at=datetime.now())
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

    # extract_pdf_report sekarang murni parsing, TIDAK menyentuh DB sama sekali.
    totals, text, credit_rows, debit_sales_items = extract_pdf_report(db, path)

    pr = db.query(PdfReport).filter(PdfReport.session_id == session_id).first()
    if not pr:
        pr = PdfReport(session_id=session_id)
        db.add(pr)
    pr.file_path = path
    pr.extracted_text = text

    # Simpan rincian pecahan K.Debit di totals_json supaya bisa dipakai lagi
    # nanti saat run-validation (Tahap A).
    totals["debit_items_breakdown"] = debit_sales_items
    pr.totals_json = totals
    db.commit()

    # Piutang hari ini di-reset kalau PDF diupload ulang.
    db.query(CreditEntry).filter(CreditEntry.session_id_asal == session_id).delete(synchronize_session=False)
    db.commit()

    for row in credit_rows:
        for deb in (row.get("debtors") or []):
            nama_parsed = deb.get("name")
            if not nama_parsed or nama_parsed.strip() == "" or "Tanpa Nama" in nama_parsed:
                continue

            nominal_debitur = int(deb.get("amount") or 0)
            ce = CreditEntry(
                nama_debitur=nama_parsed.strip(),
                nominal_awal=nominal_debitur,
                sisa=nominal_debitur,
                status="OUTSTANDING",
                session_id_asal=session_id,
                keterangan=row.get("note") or "Auto-parsed via Granular Column Parser",
            )
            db.add(ce)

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
        text = ocr_text_from_image(path)
        entries = parse_bca_mutasi(text)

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
                tx_date=e.get("date")  # <--- 🟢 TAMBAHKAN BARIS INI
            )
            db.add(te)
            db.flush()
            created_entries.append({
                "id": te.id, "type": te.tx_type, "amount": te.amount,
                "name": te.name, "note": te.note,
                "date": str(te.tx_date) # Ikut sertakan di respon preview jika mau
            })

        db.commit()
        saved.append({"image_id": ti.id, "path": ti.file_path, "entries": created_entries})

    s.status = "READY"
    db.commit()


    log_action(db, user.id, "sessions.upload_transfers", {"session_id": session_id, "count": len(saved)})
    return {"items": saved}


@router.post("/{session_id}/cash-transactions")
def set_cash_transactions(session_id: int, body: CashTxRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    s = db.query(ValidationSession).filter(ValidationSession.id == session_id, ValidationSession.user_id == user.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")

    db.query(CashTransaction).filter(
        CashTransaction.session_id == session_id,
        CashTransaction.type.in_(["SAFE_IN", "DRAWER_OUT"]),
    ).delete(synchronize_session=False)
    db.commit()

    for it in body.items:
        if it.type not in ("SAFE_IN", "DRAWER_OUT"):
            raise HTTPException(status_code=400, detail="type must be SAFE_IN / DRAWER_OUT")
        if it.amount < 0:
            raise HTTPException(status_code=400, detail="amount must be >= 0")
        ct = CashTransaction(session_id=session_id, type=it.type, amount=it.amount, note=it.note)
        db.add(ct)
    

    s.status = "READY"
    db.commit()

    log_action(db, user.id, "sessions.cash_transactions", {"session_id": session_id, "count": len(body.items)})
    return {"message": "ok"}


@router.post("/{session_id}/run-validation", response_model=ValidationRunResponse)
def run_validation_endpoint(session_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    s = db.query(ValidationSession).filter(ValidationSession.id == session_id, ValidationSession.user_id == user.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")

        # Reset hasil auto-match OCR lama untuk sesi ini.
    # Tujuannya agar tombol validasi aman dijalankan berkali-kali
    # dan pembayaran tidak terhitung dua kali.
    old_ocr_matches = (
        db.query(CreditPayment)
        .filter(
            CreditPayment.session_id == session_id,
            (
                (CreditPayment.method == "OCR_MATCH")
                |
                (
                    CreditPayment.note.like(
                        "Auto-matched via Exact Pelunasan OCR:%"
                    )
                )
            ),
        )
        .all()
    )

    for payment in old_ocr_matches:
        credit = (
            db.query(CreditEntry)
            .filter(CreditEntry.id == payment.credit_entry_id)
            .first()
        )

        if credit:
            # Kembalikan nilai piutang sebelum dihitung ulang.
            credit.sisa = min(
                credit.nominal_awal,
                credit.sisa + payment.amount,
            )

            if credit.sisa == credit.nominal_awal:
                credit.status = "OUTSTANDING"
            elif credit.sisa > 0:
                credit.status = "PARTIAL"
            else:
                credit.status = "LUNAS"

            if credit.sisa > 0:
                credit.tanggal_lunas = None

        db.delete(payment)

    db.commit()
    
    # -------------------------------------------------------------------
    # TAHAP A: Rekonsiliasi K.Debit PDF vs mutasi bank OCR (exact 1-ke-1)
    # -------------------------------------------------------------------
    pdf_report = db.query(PdfReport).filter(PdfReport.session_id == session_id).first()
    pdf_debit_items = []
    if pdf_report and pdf_report.totals_json:
        pdf_debit_items = pdf_report.totals_json.get("debit_items_breakdown") or []

    all_ocr_entries = db.query(TransferEntry).filter(
        TransferEntry.session_id == session_id,
        TransferEntry.tx_type == "CR",
    ).all()

    # Dedup baris OCR yang keparse dobel (bug WhatsApp compression artifact dsb).
    cleaned_ocr_items = []
    seen_signatures = set()
    for entry in all_ocr_entries:
        nama_ocr = (entry.name or "UNKNOWN").strip().upper()
        signature = (nama_ocr, entry.amount)
        if signature in seen_signatures:
            continue
        seen_signatures.add(signature)
        cleaned_ocr_items.append({"id": entry.id, "nama": nama_ocr, "nominal": entry.amount, "matched": False, "tanggal_riil": entry.tx_date})

    for pdf_item in pdf_debit_items:
        pdf_nominal = clean_money_value(pdf_item.get("nominal", 0))
        for ocr_item in cleaned_ocr_items:
            if not ocr_item["matched"] and ocr_item["nominal"] == pdf_nominal:
                ocr_item["matched"] = True
                break

    surplus_ocr_items = [i for i in cleaned_ocr_items if not i["matched"]]
    surplus_ocr_items.sort(key=lambda x: x["nominal"])

    # -------------------------------------------------------------------
    # TAHAP B: Pelunasan piutang OUTSTANDING, HANYA exact match 1-ke-1.
    # Kalau nominal exact ketemu lebih dari satu kandidat piutang, JANGAN
    # auto-lunasin -- ambigu, biarkan tetap OUTSTANDING untuk dipilih
    # manual di frontend. Ini mencegah salah tempel piutang orang lain.
    # -------------------------------------------------------------------

    surplus_riil_items = []  # <-- 1. PERBAIKAN: Wadah bersih untuk sisa OCR agar dilempar ke UI
    for ocr_item in surplus_ocr_items:
        candidates = (
            db.query(CreditEntry)
            .join(
                ValidationSession,
                ValidationSession.id == CreditEntry.session_id_asal,
            )
            .filter(
                # Jangan mengambil kredit milik user lain.
                ValidationSession.user_id == user.id,

                # Kredit boleh berasal dari sesi sekarang
                # atau sesi-sesi sebelumnya.
                ValidationSession.report_date <= s.report_date,

                # Kredit partial juga boleh dilunasi jika
                # nominal mutasi sama dengan nilai sisanya.
                CreditEntry.status.in_(["OUTSTANDING", "PARTIAL"]),

                # Exact nominal match.
                CreditEntry.sisa == ocr_item["nominal"],
            )
            .order_by(CreditEntry.tanggal_dibuat.asc())
            .all()
        )

        if len(candidates) != 1:
            # 0 kandidat -> surplus riil, biarkan.
            # >1 kandidat -> ambigu, biarkan semua tetap OUTSTANDING.
            #penambahan
            # 0 atau >1 kandidat -> Masuk ke Isolasi Surplus Riil untuk dashboard UI manual
            surplus_riil_items.append({
                "nama": ocr_item["nama"],
                "nominal": ocr_item["nominal"],
                "keterangan": "Dana mutasi tidak dikenal / Ambigu (Isolasi Surplus)"
            })
            continue

        credit = candidates[0]
        credit.status = "LUNAS"
        credit.sisa = 0
        # tanggal_lunas_riil = ocr_item.get("date", datetime.utcnow())
        # 1. Ambil dulu datanya dari ocr_item
        tgl_lunas = ocr_item.get("tanggal_riil")

        if not tgl_lunas:
            tgl_lunas = datetime.now()
        elif not isinstance(tgl_lunas, datetime):
            tgl_lunas = datetime.combine(
                tgl_lunas,
                datetime.min.time(),
            )

        credit.tanggal_lunas = tgl_lunas # Simpan ke database
        # credit.keterangan = f"Lunas via OCR CREDIT X MUTASI {ocr_item['nama']} pada {tgl_lunas.strftime('%d/%m %H:%M')}"
        credit.keterangan = (
            f"Lunas via OCR — Mutasi {ocr_item['nama']} tgl {tgl_lunas.strftime('%d/%m %H:%M') }"
        )
        payment = CreditPayment(
            credit_entry_id=credit.id,

            # Sesi tempat pembayaran ditemukan,
            # bukan sesi asal piutang.
            session_id=session_id,

            amount=ocr_item["nominal"],

            # Bedakan pembayaran hasil OCR dari pembayaran manual.
            method="OCR_MATCH",

            paid_at=tgl_lunas,

            note=(
                "Auto-matched via Exact Pelunasan OCR: "
                f"{ocr_item['nama']} "
                f"tgl {tgl_lunas.strftime('%d/%m %H:%M')}"
            ),
        )
        db.add(payment)
        ocr_item["matched"] = True

    db.commit()

    # -------------------------------------------------------------------
    # TAHAP C: sisanya (surplus riil / kombinasi ambigu) dibiarkan murni --
    # tidak ada auto-combo/subset-sum. Diselesaikan manual di frontend.
    # -------------------------------------------------------------------

    vr = run_validation(db, session_id)
    #perubahan
    # db.execute(table_text("DELETE FROM credit_entries WHERE nama_debitur = 'Tanpa Nama'"))
    # db.commit()

    s.status = "VALIDATED"
    db.commit()

    log_action(db, user.id, "sessions.run_validation", {"session_id": session_id, "is_valid": vr.is_valid})
    return ValidationRunResponse(
        debit_pdf=vr.debit_pdf,
        debit_ss=vr.debit_ss,
        tunai_pdf=vr.tunai_pdf,
        tunai_input_net=vr.tunai_input_net,
        debit_diff=vr.debit_diff,
        tunai_diff=vr.tunai_diff,
        is_valid=vr.is_valid,
        debit_diff_setelah_piutang=vr.debit_diff_setelah_piutang,
        surplus_riil=surplus_riil_items  # <-- PASTIKAN INI IKUT DIKIRIM KE FRONTEND
    )

@router.post("/{session_id}/adjust-manual")
def adjust_manual(
    session_id: int,
    body: ManualAdjustmentRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session_obj = (
        db.query(ValidationSession)
        .filter(
            ValidationSession.id == session_id,
            ValidationSession.user_id == user.id,
        )
        .first()
    )

    if not session_obj:
        raise HTTPException(
            status_code=404,
            detail="Session not found",
        )

    # =========================================================
    # PENYESUAIAN SELISIH KAS
    # =========================================================
    allocations = []

    if body.adjustment_type == "CASH":

    # =====================================================
    # MODE NOMINAL: koreksi tunai tanpa memilih piutang
    # =====================================================
        if body.mode == "NOMINAL":
            adjustment = CashTransaction(
                session_id=session_id,
                type="MANUAL_CASH",
                amount=body.amount,
                note=f"Penyesuaian manual kas: {body.note}",
            )

            # Ini tetap ada untuk mode NOMINAL.
            db.add(adjustment)

        # =====================================================
        # MODE CREDIT_ENTRIES: bayar beberapa piutang
        # =====================================================
        elif body.mode == "CREDIT_ENTRIES":
            available_cash = get_remaining_cash_surplus(
                db,
                session_id,
            )

            if available_cash <= 0:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "Tidak ada sisa selisih CASH yang dapat "
                        "dialokasikan ke piutang."
                    ),
                )

            if body.amount > available_cash:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "Nominal pembayaran melebihi sisa CASH. "
                        f"Maksimal Rp {available_cash:,}."
                    ),
                )
            credit_ids = list(
                dict.fromkeys(body.credit_entry_ids)
            )

            if not credit_ids:
                raise HTTPException(
                    status_code=400,
                    detail="Pilih minimal satu piutang.",
                )

            credits = (
                db.query(CreditEntry)
                .join(
                    ValidationSession,
                    ValidationSession.id
                    == CreditEntry.session_id_asal,
                )
                .filter(
                    CreditEntry.id.in_(credit_ids),
                    ValidationSession.user_id == user.id,
                    ValidationSession.report_date
                    <= session_obj.report_date,
                    CreditEntry.status.in_(
                        ["OUTSTANDING", "PARTIAL"]
                    ),
                    CreditEntry.sisa > 0,
                )
                .all()
            )

            credit_by_id = {
                credit.id: credit
                for credit in credits
            }

            if len(credit_by_id) != len(credit_ids):
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "Ada piutang yang tidak ditemukan, "
                        "sudah lunas, atau tidak dapat digunakan."
                    ),
                )

            total_sisa = sum(
                int(credit_by_id[credit_id].sisa or 0)
                for credit_id in credit_ids
            )

            if body.amount > total_sisa:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "Nominal tunai melebihi total sisa "
                        f"piutang terpilih Rp {total_sisa:,}."
                    ),
                )

            remaining = int(body.amount)
            paid_at = datetime.now()

            for credit_id in credit_ids:
                if remaining <= 0:
                    break

                credit = credit_by_id[credit_id]
                current_sisa = int(credit.sisa or 0)

                payment_amount = min(
                    remaining,
                    current_sisa,
                )

                if payment_amount <= 0:
                    continue

                payment = CreditPayment(
                    credit_entry_id=credit.id,
                    session_id=session_id,
                    amount=payment_amount,
                    method="CASH",
                    paid_at=paid_at,
                    note=(
                        "Pembayaran tunai manual melalui "
                        f"Adjust Selisih Tunai: {body.note}"
                    ),
                )

                # Untuk mode pilih piutang, yang di-add adalah payment.
                db.add(payment)

                credit.sisa = (
                    current_sisa - payment_amount
                )

                if credit.sisa == 0:
                    credit.status = "LUNAS"
                    credit.tanggal_lunas = paid_at
                else:
                    credit.status = "PARTIAL"
                    credit.tanggal_lunas = None

                allocations.append(
                    {
                        "credit_entry_id": credit.id,
                        "nama_debitur": credit.nama_debitur,
                        "dibayar": payment_amount,
                        "sisa": credit.sisa,
                        "status": credit.status,
                    }
                )

                remaining -= payment_amount
            remaining_cash = (
                available_cash - int(body.amount)
            )

        else:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Mode CASH harus NOMINAL "
                    "atau CREDIT_ENTRIES."
                ),
            )

    # =========================================================
    # PENYESUAIAN SELISIH DEBIT MELALUI PIUTANG
    # =========================================================
    elif body.adjustment_type == "DEBIT":
        if body.mode != "CREDIT_ENTRY":
            raise HTTPException(
                status_code=400,
                detail=(
                    "Penyesuaian DEBIT nominal langsung belum didukung. "
                    "Silakan pilih data kredit/piutang."
                ),
            )

        if not body.credit_entry_id:
            raise HTTPException(
                status_code=400,
                detail="Pilih piutang yang akan digunakan.",
            )

        credit = (
            db.query(CreditEntry)
            .join(
                ValidationSession,
                ValidationSession.id == CreditEntry.session_id_asal,
            )
            .filter(
                CreditEntry.id == body.credit_entry_id,
                ValidationSession.user_id == user.id,
            )
            .first()
        )

        if not credit:
            raise HTTPException(
                status_code=404,
                detail="Data piutang tidak ditemukan.",
            )

        if credit.status == "LUNAS" or credit.sisa <= 0:
            raise HTTPException(
                status_code=400,
                detail="Piutang tersebut sudah lunas.",
            )

        if body.amount > credit.sisa:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Nominal penyesuaian melebihi sisa piutang "
                    f"Rp {credit.sisa:,}."
                ),
            )

        paid_at = datetime.now()

        payment = CreditPayment(
            credit_entry_id=credit.id,

            # Sesi tempat penyesuaian dilakukan.
            session_id=session_id,

            amount=body.amount,
            method="MANUAL_DEBIT",
            paid_at=paid_at,
            note=f"Penyesuaian manual debit: {body.note}",
        )

        db.add(payment)

        credit.sisa -= body.amount

        if credit.sisa == 0:
            credit.status = "LUNAS"
            credit.tanggal_lunas = paid_at
        else:
            credit.status = "PARTIAL"
            credit.tanggal_lunas = None

    # Input berubah, validasi terakhir tetap disimpan tetapi perlu
    # dijalankan ulang melalui tombol Jalankan Validasi.
    session_obj.status = "READY"

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Gagal menyimpan penyesuaian.",
        )

    log_action(
        db,
        user.id,
        "sessions.adjust_manual",
        {
            "session_id": session_id,
            "adjustment_type": body.adjustment_type,
            "mode": body.mode,
            "amount": body.amount,
            "credit_entry_id": body.credit_entry_id,
            "note": body.note,
        },
    )

    return {
        "message": (
            "Penyesuaian berhasil disimpan. "
            "Silakan jalankan validasi ulang."
        ),
        "session_id": session_id,
        "adjustment_type": body.adjustment_type,
        "amount": body.amount,
        "allocations": allocations,
        "remaining_cash": remaining_cash,
    }

@router.get("/{session_id}/available-credits")
def get_available_credits(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    current_session = (
        db.query(ValidationSession)
        .filter(
            ValidationSession.id == session_id,
            ValidationSession.user_id == user.id,
        )
        .first()
    )

    if not current_session:
        raise HTTPException(
            status_code=404,
            detail="Session not found",
        )

    rows = (
        db.query(
            CreditEntry,
            ValidationSession.report_date,
        )
        .join(
            ValidationSession,
            ValidationSession.id
            == CreditEntry.session_id_asal,
        )
        .filter(
            ValidationSession.user_id == user.id,
            ValidationSession.report_date
            <= current_session.report_date,
            CreditEntry.status.in_(
                ["OUTSTANDING", "PARTIAL"]
            ),
            CreditEntry.sisa > 0,
            CreditEntry.nama_debitur.isnot(None),
        )
        .order_by(
            ValidationSession.report_date.asc(),
            CreditEntry.tanggal_dibuat.asc(),
        )
        .all()
    )

    return [
        {
            "id": credit.id,
            "nama_debitur": credit.nama_debitur,
            "nominal_awal": int(
                credit.nominal_awal or 0
            ),
            "sisa": int(credit.sisa or 0),
            "status": credit.status,
            "session_id_asal": credit.session_id_asal,
            "report_date": str(report_date),
            "keterangan": credit.keterangan,
        }
        for credit, report_date in rows
    ]


@router.get("/{session_id}/cash-adjustment-limit")
def get_cash_adjustment_limit(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session_obj = (
        db.query(ValidationSession)
        .filter(
            ValidationSession.id == session_id,
            ValidationSession.user_id == user.id,
        )
        .first()
    )

    if not session_obj:
        raise HTTPException(
            status_code=404,
            detail="Session not found",
        )

    available_cash = get_remaining_cash_surplus(
        db,
        session_id,
    )

    return {
        "available_cash": available_cash,
    }


@router.get("/{session_id}", response_model=SessionDetailResponse)
def session_detail(session_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    s = db.query(ValidationSession).filter(ValidationSession.id == session_id, ValidationSession.user_id == user.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # from app.services.validation_service import run_validation
    # run_validation(db, session_id=session_id)

    pdf = db.query(PdfReport).filter(PdfReport.session_id == session_id).first()
    vr = db.query(ValidationResult).filter(ValidationResult.session_id == session_id).first()

    transfer_sum = compute_transfer_sum(db, session_id)
    cash_physical = compute_cash_physical(db, session_id)
    credits = db.query(CreditEntry).filter(CreditEntry.session_id_asal == session_id).all()

    session_resp = SessionResponse(id=s.id, report_date=str(s.report_date), status=s.status, created_at=str(s.created_at))
    vresp = None
    if vr:
        vresp = ValidationRunResponse(
            debit_pdf=vr.debit_pdf, debit_ss=vr.debit_ss,
            tunai_pdf=vr.tunai_pdf, tunai_input_net=vr.tunai_input_net,
            debit_diff=vr.debit_diff, tunai_diff=vr.tunai_diff,
            is_valid=vr.is_valid,
            debit_diff_setelah_piutang=vr.debit_diff_setelah_piutang,
        )

    return SessionDetailResponse(
        session=session_resp,
        pdf_totals=(pdf.totals_json if pdf else None),
        transfer_sum=transfer_sum,
        cash_net=cash_physical,
        validation=vresp,
        credits=credits,
    )


@router.delete("/{session_id}")
def delete_session(session_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    session_obj = db.query(ValidationSession).filter(ValidationSession.id == session_id).first()
    if not session_obj:
        raise HTTPException(status_code=404, detail="Sesi tidak ditemukan")

    db.query(TransferEntry).filter(TransferEntry.session_id == session_id).delete(synchronize_session=False)
    db.query(TransferImage).filter(TransferImage.session_id == session_id).delete(synchronize_session=False)
    db.query(PdfReport).filter(PdfReport.session_id == session_id).delete(synchronize_session=False)
    db.query(CashTransaction).filter(CashTransaction.session_id == session_id).delete(synchronize_session=False)
    db.query(ValidationResult).filter(ValidationResult.session_id == session_id).delete(synchronize_session=False)

    entries = db.query(CreditEntry).filter(CreditEntry.session_id_asal == session_id).all()
    entry_ids = [e.id for e in entries]
    if entry_ids:
        db.query(CreditPayment).filter(CreditPayment.credit_entry_id.in_(entry_ids)).delete(synchronize_session=False)

    db.query(CreditEntry).filter(CreditEntry.session_id_asal == session_id).delete(synchronize_session=False)

    db.delete(session_obj)
    db.commit()

    return {"status": "success", "detail": f"Sesi #{session_id} berhasil dibersihkan total."}