from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime

from app.models.pdf_report import PdfReport
from app.models.cash_transaction import CashTransaction
from app.models.validation_result import ValidationResult
from app.models.transfer_entry import TransferEntry
from app.models.credit import CreditEntry, CreditPayment
from app.services.template_service import get_settings
from app.services.credit_service import proses_selisih_debit


def compute_cash_physical(db: Session, session_id: int) -> int:
    items = (
        db.query(CashTransaction)
        .filter(CashTransaction.session_id == session_id)
        .all()
    )
    safe_in = sum(x.amount for x in items if x.type == "SAFE_IN")
    drawer_out = sum(x.amount for x in items if x.type == "DRAWER_OUT")
    return safe_in + drawer_out


# def compute_transfer_sum(db: Session, session_id: int) -> int:
#     """
#     Membaca mutasi bank masuk (CR), namun OTOMATIS MEMOTONG/MENGURANGI
#     jika terdeteksi transaksi tersebut merupakan pembayaran utang pelanggan harian.
#     """
#     # Ambil semua data transfer masuk harian dari OCR screenshot bank
#     all_transfers = (
#         db.query(TransferEntry)
#         .filter(TransferEntry.session_id == session_id)
#         .filter(TransferEntry.tx_type == "CR")
#         .all()
#     )
    
#     total_omset_debit_hari_ini = 0
    
#     for transfer in all_transfers:
#         # Cek apakah nominal transfer ocr cocok dengan utang piutang pelanggan yang belum lunas
#         # Kita batasi pencarian di credit_summary yang berelasi dengan session harian ini
#         piutang_cocok = (
#             db.query(CreditDebtor)
#             .join(CreditSummary)
#             .filter(CreditSummary.session_id == session_id)
#             .filter(CreditDebtor.amount == transfer.amount)
#             .filter(CreditDebtor.status == "BELUM_LUNAS")
#             .first()
#         )
        
#         if piutang_cocok:
#             # === LOGIKA UTANG BERKURANG SENDIRI (OTOMATIS) ===
#             piutang_cocok.status = "LUNAS"
            
#             # Catat log history pembayarannya ke table payments
#             payment_log = CreditPayment(
#                 debtor_id=piutang_cocok.id,
#                 paid_at=datetime.utcnow(),
#                 method="DEBIT",
#                 amount=transfer.amount
#             )
#             db.add(payment_log)
            
#             # KARENA INI BAYAR UTANG, MAKA JANGAN MASUKKAN KE OMEST DEBIT PENJUALAN HARI INI
#             continue
#         else:
#             # Jika nominal tidak ada yang cocok di daftar utang piutang, berarti PENJUALAN BARU HARI INI
#             total_omset_debit_hari_ini += transfer.amount
            
#     db.commit()
#     return total_omset_debit_hari_ini

def compute_transfer_sum(db: Session, session_id: int) -> int:
    """Jumlah semua transfer masuk (CR) hari ini, tanpa filter apapun.
    Matching ke SV Credit sudah ditangani terpisah di credit_service.py,
    dijalankan terhadap debit_diff, bukan per-transfer di sini."""
    all_transfers = (
        db.query(TransferEntry)
        .filter(TransferEntry.session_id == session_id)
        .filter(TransferEntry.tx_type == "CR")
        .all()
    )
    return sum(t.amount for t in all_transfers)


from app.services.credit_service import proses_selisih_debit

def run_validation(db: Session, session_id: int) -> ValidationResult:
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

    is_valid = (abs(debit_diff) <= tolerance) and (abs(tunai_diff) <= tolerance)

    # 👇 BARU: proses SV Credit dari selisih debit
    hasil_credit = proses_selisih_debit(db, session_id=session_id, selisih_debit=debit_diff)

    vr = db.query(ValidationResult).filter(ValidationResult.session_id == session_id).first()
    if not vr:
        vr = ValidationResult(session_id=session_id)
        db.add(vr)

    vr.debit_pdf = debit_pdf
    vr.debit_ss = debit_ss
    vr.tunai_pdf = tunai_pdf
    vr.tunai_input_net = cash_physical
    vr.debit_diff = debit_diff
    vr.tunai_diff = tunai_diff
    vr.is_valid = is_valid

    db.commit()
    db.refresh(vr)
    return vr