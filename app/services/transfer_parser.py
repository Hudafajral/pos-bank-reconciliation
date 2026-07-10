# import re
# from typing import List, Dict, Optional
# from app.utils.money import parse_idr_to_int

# DATE_RE = re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$")
# AMOUNT_RE = re.compile(r"^\d[\d\.,]*$")


import re
from typing import List, Dict, Optional
from app.utils.money import parse_idr_to_int
from datetime import datetime

DATE_RE = re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$")
AMOUNT_RE = re.compile(r"^\d[\d\.,]*$")

AMT_IN_LINE = re.compile(r'(\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{2})?)')

# batas aman agar saldo/angka noise kebuang
MAX_TX = 20_000_000      # 20 juta
MIN_TX = 1_000           # 1 ribu


def _pick_amount(cands: List[int]) -> Optional[int]:
    if not cands:
        return None

    # filter noise
    c2 = [x for x in cands if MIN_TX <= x <= MAX_TX]
    if not c2:
        # kalau semua kebuang, fallback ambil yang terkecil (lebih aman daripada terbesar)
        return min(cands)

    # kalau ada beberapa, ambil yang PALING KECIL di range (saldo biasanya besar)
    # tapi kalau nominal transaksi kamu sering besar (jutaan), ini tetap aman karena range MAX_TX 20jt
    return min(c2)

def _parse_money_line(line: str) -> Optional[int]:
    """Parse a line yang isinya murni angka nominal (boleh pakai koma/titik ribuan,
    HARUS diakhiri 2 digit desimal seperti '.00'), balikin nilai int dalam rupiah.
    None kalau bukan pola nominal (mis. nomor referensi seperti '0938' yang tidak
    punya bagian desimal, supaya tidak salah dianggap nominal transaksi)."""
    s = line.strip()
    if not re.match(r"^\d[\d.,]*[.,]\d{2}$", s):
        return None
    digits = re.sub(r"[.,]", "", s)
    if len(digits) < 3:
        return None
    return int(digits[:-2])  # buang 2 digit desimal terakhir


def extract_amount_from_block(block_lines: list[str]) -> int:
    # Kandidat "angka mentah": baris nominal PALING ATAS di blok (biasanya persis
    # setelah baris kode transaksi, format tanpa/​dengan separator ribuan, mis. "84500.00").
    raw_candidate: Optional[int] = None
    for line in block_lines:
        v = _parse_money_line(line)
        if v is not None:
            raw_candidate = v
            break

    # Kandidat "angka final": baris nominal PALING BAWAH yang berformat ribuan
    # (mis. "84,500.00"), ini yang biasanya jadi nilai transaksi resmi.
    final_candidate: Optional[int] = None
    for line in reversed(block_lines):
        m = AMT_IN_LINE.search(line)
        if not m:
            continue
        raw2 = m.group(1).replace(".", "").replace(",", "")
        if len(raw2) >= 3:
            final_candidate = int(raw2[:-2])
            break

    if final_candidate is None:
        return raw_candidate or 0
    if raw_candidate is None:
        return final_candidate

    # Kalau angka mentah dan angka final TIDAK cocok, ini indikasi salah satu
    # hasil OCR-nya rusak (umumnya terjadi pada blok yang ke-duplikat akibat
    # screenshot panjang/scroll capture). Dalam kasus begini, percayakan ke
    # angka mentah karena posisinya lebih dekat ke kode transaksi dan tidak
    # melewati baris catatan/nama yang bisa mengganggu OCR.
    if raw_candidate != final_candidate:
        return raw_candidate

    return final_candidate

HEADER_DATE_RE = re.compile(r"^\d{1,2}/\d{1,2}/\d{4}\b")

def is_tx_header(line: str) -> bool:
    # Setiap baris transaksi BARU di mutasi BCA selalu diawali tanggal (DD/MM/YYYY),
    # baik jenisnya TRSF E-BANKING, KR OTOMATIS, BI-FAST, dll.
    # Jangan batasi hanya ke "TRSF E-BANKING" — banyak jenis transaksi lain
    # yang formatnya beda dan sebelumnya ikut "tertelan" ke blok transaksi sebelumnya.
    return bool(HEADER_DATE_RE.match(line.strip()))

def parse_bca_mutasi(text: str) -> List[Dict]:
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    out: List[Dict] = []

    i = 0
    while i < len(lines):
        if not is_tx_header(lines[i]):
            i += 1
            continue

        header = lines[i].upper()

        # 🟢 TAMBAHKAN: Ekstraksi Tanggal dari header
        # Mencari pola "09/07" atau "09-07" di dalam header
        date_match = re.search(r"(\d{2})[/\-](\d{2})", header)
        # parsed_date = datetime.utcnow() # Default ke hari ini
        if date_match:
            day = int(date_match.group(1))
            month = int(date_match.group(2))
            parsed_date = datetime(2026, month, day)
        else:
            parsed_date = datetime.utcnow()  # Default ke hari ini jika tidak ada tanggal

        u = header.upper()
        tx_type = "CR" if " CR" in u else ("DB" if (" DB" in u or " 08" in u or "0B" in u) else None)


        # ambil block sampai ketemu header transaksi berikutnya ATAU footer saldo
        block_lines: List[str] = []
        j = i + 1
        while j < len(lines) and not is_tx_header(lines[j]):
            u = lines[j].upper()
            # stop jika masuk bagian footer
            if "SALDO AWAL" in u or "SALDO AKHIR" in u or "KREDIT MUTASI" in u or "MUTASI DEBET" in u:
                break
            block_lines.append(lines[j])
            j += 1

        # kalau tx_type gak kebaca, coba cari CR/DB di dalam block 1-2 baris pertama
        if tx_type is None:
            head2 = " ".join(block_lines[:3]).upper()
            if " CR" in head2:
                tx_type = "CR"
            elif " DB" in head2:
                tx_type = "DB"
            else:
                i = j
                continue

        # name: baris uppercase yang bukan noise
        # Perlu di-skip juga token nama rel/metode transfer (LLG-MANDIRI, BI-FAST, GOPAY, dst)
        # yang sering muncul di baris pertama blok KR OTOMATIS / BI-FAST / e-wallet,
        # supaya tidak salah ke-pick sebagai nama pengirim.
        name: Optional[str] = None
        BAD_NAME_TOKENS = [
            "BASIS", "DATA", "MUTASI", "TRSF", "BCA", "E-BANKING", "EBANKING",
            "LLG", "MANDIRI", "OTOMATIS", "BI-FAST", "BIFAST", "RTGS", "SKN",
            "KLIRING", "GOPAY", "OVO", "DANA", "SHOPEEPAY", "LINKAJA",
            "TRANSFER", "BANK",
        ]
        for s in block_lines:
            if re.match(r"^[A-Z][A-Z\s\.\-]{4,}$", s):
                su = s.upper()
                if not any(b in su for b in BAD_NAME_TOKENS):
                    name = s.strip()
                    break

        # note: baris yang ada huruf kecil
        note: Optional[str] = None
        for s in block_lines:
            if re.search(r"[a-z]", s) and len(s) >= 6:
                note = s.strip()
                break

        amount = extract_amount_from_block(block_lines)

        # filter: jangan masukkan saldo akhir sebagai transaksi
        if amount and amount >= 6_000_000 and ("SALDO" in " ".join(lines[max(i-3,0):min(i+20,len(lines))]).upper()):
            # kalau area sekitar ada kata SALDO, skip
            amount = 0

        if amount:
            entry = {
                "date": parsed_date,
                "tx_type": tx_type,
                "amount": int(amount),
                "name": name,
                "note": note,
            }
            # Deteksi duplikat akibat screenshot panjang (scroll capture) yang
            # menyambung dan mengulang SEKELOMPOK baris transaksi (tidak selalu
            # persis bersebelahan — bisa berselang-seling, misal: A, B, A, B).
            # Jadi cek beberapa entri terakhir, bukan cuma entri tepat sebelumnya.
            header_code = block_lines[0].strip() if block_lines else ""
            LOOKBACK = 4
            is_dup = False
            if header_code:
                for prev in out[-LOOKBACK:]:
                    if (
                        prev["name"] == name
                        and prev.get("note") == note
                        and prev.get("_header_code") == header_code
                    ):
                        is_dup = True
                        break
            if not is_dup:
                entry["_header_code"] = header_code
                out.append(entry)

        i = j

    for e in out:
        e.pop("_header_code", None)
    return out