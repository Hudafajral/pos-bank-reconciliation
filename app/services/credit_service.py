from itertools import combinations
from sqlalchemy.orm import Session
from datetime import datetime, timezone

from app.models.credit import CreditEntry, CreditPayment

# Batas jumlah entry yang boleh dicoba brute-force kombinasinya.
# 2^n kombinasi -> di atas ini brute force jadi mahal. Kalau di praktik
# jumlah piutang outstanding sering lebih dari ini, kasih tau nanti diganti
# jadi DP subset-sum (lebih efisien untuk n besar).
MAX_ENTRIES_UNTUK_KOMBINASI = 15


def _cari_kombinasi_match(entries: list[CreditEntry], target: int) -> list[CreditEntry] | None:
    """
    Cari subset dari `entries` yang total `sisa`-nya persis == target.
    Dicoba mulai dari kombinasi 1 entry (match lama/paling umum), baru
    naik ke 2, 3, dst -- supaya kalau ada match tunggal, itu yang dipakai duluan
    (lebih murah & lebih masuk akal daripada langsung nyari kombinasi banyak).
    """
    n = len(entries)
    if n == 0:
        return None
    if n > MAX_ENTRIES_UNTUK_KOMBINASI:
        # Fallback aman: tetap coba match tunggal (kombinasi r=1) walau
        # jumlah entry kebanyakan untuk brute force penuh.
        for e in entries:
            if e.sisa == target:
                return [e]
        return None

    for r in range(1, n + 1):
        for combo in combinations(entries, r):
            if sum(e.sisa for e in combo) == target:
                return list(combo)
    return None


def proses_selisih_debit(db: Session, session_id: int, selisih_debit: int) -> dict | None:
    """
    Dipanggil setiap kali validasi sesi dijalankan.

    Coba cari SATU ATAU LEBIH entry outstanding/partial (dari sesi manapun)
    yang total sisa-nya persis sama dengan selisih_debit. Kalau ketemu,
    semua entry itu ditandai LUNAS sekaligus (artinya: uang lebih di transfer
    hari ini = pembayaran piutang lama, bukan penjualan baru).

    Kalau tidak ada kombinasi yang cocok sama sekali, baru dibuat entry baru
    (artinya: uang lebih itu belum bisa dijelaskan sebagai pembayaran piutang
    manapun yang tercatat).
    """
    if selisih_debit <= 0:
        return None

    kandidat = (
        db.query(CreditEntry)
        .filter(CreditEntry.status.in_(["OUTSTANDING", "PARTIAL"]))
        .order_by(CreditEntry.tanggal_dibuat.asc())
        .all()
    )

    now = datetime.now(timezone.utc)
    match_list = _cari_kombinasi_match(kandidat, selisih_debit)

    if match_list:
        matched_ids = []
        for entry in match_list:
            jumlah_bayar = entry.sisa  # lunasin persis sisa entry ini

            entry.sisa = 0
            entry.status = "LUNAS"
            entry.tanggal_lunas = now

            payment = CreditPayment(
                credit_entry_id=entry.id,
                session_id=session_id,
                amount=jumlah_bayar,
                method="AUTO_MATCH",
                paid_at=now,
            )
            db.add(payment)
            matched_ids.append(entry.id)

        db.commit()

        return {
            "aksi": "LUNAS_AUTO_MULTI" if len(matched_ids) > 1 else "LUNAS_AUTO",
            "entry_ids": matched_ids,
        }

    entry_baru = CreditEntry(
        nama_debitur=None,
        nominal_awal=selisih_debit,
        sisa=selisih_debit,
        status="OUTSTANDING",
        session_id_asal=session_id,
        tanggal_dibuat=now,
    )
    db.add(entry_baru)
    db.commit()
    db.refresh(entry_baru)

    return {"aksi": "CREDIT_BARU", "entry_id": entry_baru.id}


def bayar_manual(db: Session, credit_entry_id: int, amount: int, paid_at: datetime, note: str | None):
    entry = db.query(CreditEntry).filter(CreditEntry.id == credit_entry_id).first()
    if not entry:
        return None
    if entry.sisa <= 0:
        return "ALREADY_LUNAS"
    if amount > entry.sisa:
        return "AMOUNT_EXCEEDS_SISA"

    entry.sisa -= amount

    if entry.sisa == 0:
        entry.status = "LUNAS"
        entry.tanggal_lunas = datetime.now(timezone.utc)
    else:
        entry.status = "PARTIAL"

    payment = CreditPayment(
        credit_entry_id=entry.id,
        session_id=None,
        amount=amount,
        method="MANUAL",
        paid_at=paid_at,
        note=note,
    )
    db.add(payment)
    db.commit()
    db.refresh(entry)

    return entry