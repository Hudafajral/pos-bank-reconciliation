from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime

from app.models.pdf_report import PdfReport
from app.models.cash_transaction import CashTransaction
from app.models.validation_result import ValidationResult
from app.models.transfer_entry import TransferEntry
from app.models.credit import CreditEntry, CreditPayment
from app.services.template_service import get_settings
from app.services.credit_service import proses_selisih_debit, undo_auto_match


def compute_cash_physical(db: Session, session_id: int) -> int:
    """Menghitung total uang tunai fisik yang ada di laci kasir."""
    items = (
        db.query(CashTransaction)
        .filter(CashTransaction.session_id == session_id)
        .all()
    )
    safe_in = sum(x.amount for x in items if x.type  == "SAFE_IN")
    drawer_out = sum(x.amount for x in items if x.type == "DRAWER_OUT")
    return safe_in + drawer_out


def compute_transfer_sum(db: Session, session_id: int) -> int:
    """Menghitung total transaksi transfer masuk (Credit) dari mutasi bank."""
    all_transfers = (
        db.query(TransferEntry)
        .filter(TransferEntry.session_id == session_id)
        .filter(TransferEntry.tx_type == "CR")
        .all()
    )
    return sum(t.amount for t in all_transfers)


def run_validation(db: Session, session_id: int) -> ValidationResult:
    """Fungsi utama untuk memvalidasi penyeimbang antara mutasi bank, laporan PDF, dan piutang."""
    # 1. RESET TRANSAKSI AUTO_MATCH LAMA AGAR HITUNGAN STERIL kembali
    undo_auto_match(db, session_id=session_id)
    db.commit()

    st = get_settings(db)
    tolerance = int(st.tolerance or 0)

    pdf = db.query(PdfReport).filter(PdfReport.session_id == session_id).first()
    totals = pdf.totals_json if pdf else {}

    debit_pdf = int(totals.get("total_debit_pdf") or 0)
    tunai_pdf = int(totals.get("total_tunai_pdf") or 0)

    debit_ss = compute_transfer_sum(db, session_id)
    cash_physical = compute_cash_physical(db, session_id)

    debit_diff = debit_ss - debit_pdf
    tunai_diff = cash_physical - tunai_pdf

    # 2. JALANKAN PROSES PENCARIAN OTOMATIS (SUBSET-SUM KECIL JIKA ADA)
    # if debit_diff > 0:
    #     proses_selisih_debit(db, session_id=session_id, selisih_debit=debit_diff)
    #     db.commit()
    #     db.expire_all()

    # =========================================================================
    # KUNCI ABSOLUT: Ambil total pembayaran murni hasil pencocokan OCR (si 31.000)
    # Kita cek yang metodenya AUTO_MATCH atau OCR_MATCH agar sinkron dengan router
    # =========================================================================
    # GANTI SEPERTI INI DI validation_service.py:
    total_auto_match_murni = int(
        (
            db.query(
                func.coalesce(
                    func.sum(CreditPayment.amount),
                    0,
                )
            )
            .filter(
                CreditPayment.session_id == session_id,

                # Mendukung data baru dan data OCR lama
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
            .scalar()
        )
        or 0
    )  

    # Rumus otomatis & dinamis: Selisih Awal (497.000) - Hasil Match Otomatis Selisih
    debit_diff_setelah_piutang = debit_diff - total_auto_match_murni

    # Hitung pelunasan tunai manual (CASH) untuk balance laci kas fisik
    total_pelunasan_masuk_tunai = int(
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

    selisih_tunai_setelah_piutang = (
        tunai_diff - total_pelunasan_masuk_tunai
    )
    
    vr = db.query(ValidationResult).filter(ValidationResult.session_id == session_id).first()
    if not vr:
        vr = ValidationResult(session_id=session_id)
        db.add(vr)

    vr.debit_pdf = debit_pdf
    vr.debit_ss = debit_ss
    vr.tunai_pdf = tunai_pdf
    vr.tunai_input_net = cash_physical
    vr.debit_diff = debit_diff
    vr.tunai_diff = selisih_tunai_setelah_piutang
    
    vr.is_valid = (abs(debit_diff_setelah_piutang) <= tolerance) and (abs(selisih_tunai_setelah_piutang) <= tolerance)
    vr.debit_diff_setelah_piutang = debit_diff_setelah_piutang

    db.commit()
    db.refresh(vr)
    return vr