from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime
from app.models.credit import CreditEntry, CreditPayment


def undo_auto_match(db: Session, session_id: int) -> int:
    """Menghapus data pencocokan otomatis lama dan memulihkan sisa piutang ke semula."""
    # Bersihkan record dummy "Tanpa Nama" yang sempat dibuat pada proses sebelumnya
    db.query(CreditEntry).filter(
        CreditEntry.session_id_asal == session_id,
        CreditEntry.nama_debitur.is_(None)
    ).delete(synchronize_session=False)
    db.commit()

    # Cari dan hapus semua pembayaran otomatis murni (AUTO_MATCH)
    payments = (
        db.query(CreditPayment)
        .filter(CreditPayment.session_id == session_id)
        .filter(CreditPayment.method == "AUTO_MATCH")
        .all()
    )
    
    count = 0
    for p in payments:
        # Kembalikan saldo sisa piutang asal debitur
        entry = db.query(CreditEntry).filter(CreditEntry.id == p.credit_entry_id).first()
        if entry:
            entry.sisa += p.amount
            entry.status = "OUTSTANDING" if entry.sisa == entry.nominal_awal else "PARTIAL"
        db.delete(p)
        count += 1
        
    db.commit()
    return count


def _cari_kombinasi_match(target: int, kandidat: list[CreditEntry]) -> list[CreditEntry] | None:
    """Algoritma rekursif DFS untuk mencari kombinasi piutang yang pas dengan selisih nominal."""
    n = len(kandidat)
    
    def dfs(index: int, current_sum: int, path: list[CreditEntry]) -> list[CreditEntry] | None:
        if current_sum == target:
            return path
        if current_sum > target or index >= n:
            return None
        
        # Pilihan 1: Coba masukkan piutang kandidat saat ini
        with_current = dfs(index + 1, current_sum + kandidat[index].sisa, path + [kandidat[index]])
        if with_current is not None:
            return with_current
            
        # Pilihan 2: Lewati piutang kandidat saat ini
        without_current = dfs(index + 1, current_sum, path)
        if without_current is not None:
            return without_current
            
        return None
        
    return dfs(0, 0, [])


def proses_selisih_debit(db: Session, session_id: int, selisih_debit: int) -> dict:
    """Mencari kombinasi piutang untuk dicocokkan otomatis secara cerdas."""
    # Cari kandidat piutang outstanding milik sesi ini yang memiliki nama debitur valid
    kandidat = (
        db.query(CreditEntry)
        .filter(CreditEntry.session_id_asal == session_id)
        .filter(CreditEntry.status.in_(["OUTSTANDING", "PARTIAL"]))
        .filter(CreditEntry.nama_debitur.isnot(None))
        .filter(CreditEntry.nominal_awal < 100000)
        .order_by(CreditEntry.tanggal_dibuat.asc())
        .all()
    )

    match_list = _cari_kombinasi_match(selisih_debit, kandidat)
    now = datetime.now()

    if match_list:
        matched_ids = []
        for entry in match_list:
            # Catat transaksi pelunasan otomatis
            payment = CreditPayment(
                credit_entry_id=entry.id,
                amount=entry.sisa,
                method="AUTO_MATCH",
                paid_at=now,
                note="Lunas otomatis via sistem verifikasi matching",
                session_id=session_id
            )
            db.add(payment)
            
            # Ubah status piutang menjadi lunas
            entry.sisa = 0
            entry.status = "LUNAS"
            matched_ids.append(entry.id)
        
        db.commit()
        return {
            "aksi": "LUNAS_AUTO_MULTI" if len(matched_ids) > 1 else "LUNAS_AUTO",
            "entry_ids": matched_ids,
            "total_tercover": selisih_debit
        }

    # Jika tidak ada kombinasi yang cocok, kembalikan respon kosong (TANPA membuat record baru)
    return {"aksi": "TIDAK_ADA_MATCH", "total_tercover": 0}


def bayar_manual(db: Session, entry_id: int, amount: int, paid_at: datetime, note: str | None, method: str, payment_session_id: int | None = None) -> CreditEntry | str:
    """Mencatat pelunasan piutang secara manual oleh kasir."""
    entry = db.query(CreditEntry).filter(CreditEntry.id == entry_id).first()
    if not entry:
        return None
    if entry.status == "LUNAS":
        return "ALREADY_LUNAS"
    if amount <= 0:
        return "INVALID_AMOUNT"
    if amount > entry.sisa:
        return "AMOUNT_EXCEEDS_SISA"
    
    normalized_method = (method or "").strip().upper()
    
    if normalized_method not in ("CASH", "DEBIT"):
        return "INVALID_METHOD"

    if normalized_method == "CASH":
        database_method = "MANUAL_CASH"
        method_label = "Tunai"
    else:
        database_method = "MANUAL_DEBIT"
        method_label = "Debit"
    # Buat riwayat pembayaran baru dengan status metode TRANSFER (default non-tunai)
    payment = CreditPayment(
        credit_entry_id=entry.id,
        amount=amount,
        method=database_method,
        paid_at=paid_at,
        note=note  or f"Pembayaran manual via {method_label}",
        session_id=(
            payment_session_id
            if payment_session_id is not None
            else entry.session_id_asal
        ),
    )
    db.add(payment)
    
    # Update sisa piutang
    entry.sisa -= amount
    formatted_amount = f"{amount:,}".replace(",", ".")
    if entry.sisa == 0:
        entry.status = "LUNAS"
        entry.tanggal_lunas = paid_at

        entry.keterangan = (
            f"Lunas manual via {method_label} pada "
            f"{paid_at.strftime('%d/%m/%Y %H:%M')}"
        )
    else:
        entry.status = "PARTIAL"
        entry.tanggal_lunas = None

        entry.keterangan = (
            f"Pembayaran sebagian manual via {method_label} "
            f"Rp {formatted_amount} pada "
            f"{paid_at.strftime('%d/%m/%Y %H:%M')}"
        )
    
    db.commit()
    db.refresh(entry)
    return entry