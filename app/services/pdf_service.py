from __future__ import annotations

from typing import Dict, List, Tuple, Any
import re
import pdfplumber
from sqlalchemy.orm import Session

from app.services.ocr_service import configure_tesseract
from app.utils.money import parse_idr_to_int
from app.services.template_service import get_settings

# =============================================================================
# 1. TEXT EXTRACTION LAYER
# =============================================================================

def extract_text_pdfplumber(pdf_path: str) -> str:
    """Mengekstrak seluruh teks dari file PDF menggunakan library pdfplumber."""
    text_parts: List[str] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            t = page.extract_text() or ""
            text_parts.append(t)
    return "\n".join(text_parts)


def extract_text_ocr_fallback(pdf_path: str) -> str:
    """Fallback OCR Tesseract jika PDF berupa hasil scan/gambar kotor."""
    configure_tesseract()
    text_parts: List[str] = []

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            im = page.to_image(resolution=200).original

            import numpy as np
            import cv2
            from PIL import Image
            import pytesseract

            arr = np.array(im)
            gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
            thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1]

            t = pytesseract.image_to_string(Image.fromarray(thresh), lang="ind")
            text_parts.append(t)

    return "\n".join(text_parts)


# =============================================================================
# 2. ACCUMULATED TOTALS PARSER (baris "TOTAL :" ringkasan bawah laporan)
# =============================================================================

def parse_totals_from_text(template: dict, text: str) -> dict:
    out = {
        "total_sales_pdf": 0,
        "total_tunai_pdf": 0,
        "total_debit_pdf": 0,
        "total_kredit_pdf": 0,
    }
    if not template:
        return out

    for key, regex_str in template.items():
        if key in out and regex_str:
            match = re.search(regex_str, text, re.IGNORECASE)
            if match:
                try:
                    out[key] = parse_idr_to_int(match.group(1))
                except Exception:
                    out[key] = 0
    return out


# =============================================================================
# 3. GRANULAR ROW PARSER
# =============================================================================
# Struktur asli kolom laporan (5 angka per baris, BUKAN 4):
#   Pelanggan | Total Transaksi | Jml Bayar Tunai | Jml Bayar Kredit | Jml Bayar K.Debit | Jml Bayar K.Kredit
#
# Contoh baris nyata:
#   "PASADENA D 20   57.500   15.500   0   42.000   0"
#    -> total=57.500, tunai=15.500, kredit=0, k.debit=42.000, k.kredit=0
#
# Bug versi sebelumnya: regex cuma nunggu 4 angka, padahal baris aslinya
# selalu 5 angka -> regex gak pernah match -> semua data gagal terbaca.

ROW_PATTERN = re.compile(
    # PENTING: pemisah antar kolom pakai [ \t], BUKAN \s, supaya nama pelanggan
    # tidak pernah "menelan" baris lain (header, alamat toko, dst). \s ikut
    # match newline sehingga versi awal regex ini gagal total karena non-greedy
    # matcher melompat lintas banyak baris demi mencari 5 angka di ujung.
    r'^([A-Za-z0-9][A-Za-z0-9\.\-\/ \t]*?)[ \t]+'  # nama pelanggan (boleh ada kode spt "D8 23")
    r'([\d\.,]+)[ \t]+'                             # Total Transaksi
    r'([\d\.,]+)[ \t]+'                             # Jml Bayar Tunai
    r'([\d\.,]+)[ \t]+'                             # Jml Bayar Kredit  (piutang baru)
    r'([\d\.,]+)[ \t]+'                             # Jml Bayar K.Debit (transfer/kartu)
    r'([\d\.,]+)[ \t]*$',                            # Jml Bayar K.Kredit (ditangkap, tidak dipakai)
    re.MULTILINE
)

SKIP_KEYWORDS = ("TOTAL", "SUBTOTAL", "RINGKASAN", "GRAND", "PELANGGAN")


def parse_granularity_rows(text: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, int]]:
    """
    Parsing MURNI, tanpa sentuh database sama sekali.
    Return:
      credit_sessions_list: piutang baru (kolom Jml Bayar Kredit)
      debit_sales_items: penjualan nontunai (kolom Jml Bayar K.Debit)
      computed_totals: akumulasi Total Transaksi / Tunai / Kredit / K.Debit
                        dari SELURUH baris yang berhasil diparsing -- ini
                        dipakai sebagai sumber totals utama, supaya tidak
                        bergantung pada pdf_template_json yang sering belum
                        pernah di-setup (default-nya {} kosong).
    """
    credit_sessions_list: List[Dict[str, Any]] = []
    debit_sales_items: List[Dict[str, Any]] = []
    debtors_accumulator = []
    report_date = "AUTO_DETECTION"

    computed_totals = {
        "total_sales_pdf": 0,
        "total_tunai_pdf": 0,
        "total_debit_pdf": 0,
        "total_kredit_pdf": 0,
    }

    date_match = re.search(r'(?:Tanggal|Date)\s*:\s*([\d\-\/]+)', text, re.IGNORECASE)
    if date_match:
        report_date = date_match.group(1)

    for match in ROW_PATTERN.finditer(text):
        nama_pelanggan = match.group(1).strip()

        if not nama_pelanggan or any(k in nama_pelanggan.upper() for k in SKIP_KEYWORDS):
            continue

        try:
            total_jual = parse_idr_to_int(match.group(2))       # Total Transaksi
            tunai_amount = parse_idr_to_int(match.group(3))     # Jml Bayar Tunai
            kredit_amount = parse_idr_to_int(match.group(4))    # Jml Bayar Kredit
            debit_amount = parse_idr_to_int(match.group(5))     # Jml Bayar K.Debit
        except Exception:
            continue

        computed_totals["total_sales_pdf"] += total_jual
        computed_totals["total_tunai_pdf"] += tunai_amount
        computed_totals["total_kredit_pdf"] += kredit_amount
        computed_totals["total_debit_pdf"] += debit_amount

        if debit_amount > 0:
            debit_sales_items.append({
                "pelanggan": nama_pelanggan,
                "nominal": debit_amount,
            })

        if kredit_amount > 0:
            if "Tanpa Nama" in nama_pelanggan:
                continue
            debtors_accumulator.append({
                "name": nama_pelanggan,
                "amount": kredit_amount,
            })

    if debtors_accumulator:
        total_kredit_sum = sum(d["amount"] for d in debtors_accumulator)
        credit_sessions_list.append({
            "date": report_date,
            "total_amount": total_kredit_sum,
            "note": "Auto-parsed via Granular Column Parser",
            "debtors": debtors_accumulator,
        })

    return credit_sessions_list, debit_sales_items, computed_totals


# =============================================================================
# 4. MAIN ENTRYPOINT
# =============================================================================

MIN_TEXT_LENGTH = 50  # ambang batas: di bawah ini dianggap pdfplumber gagal ekstrak sama sekali


def extract_pdf_report(db: Session, pdf_path: str) -> Tuple[dict, str, list, list]:
    """
    Returns:
        totals, text, credit_rows, debit_sales_items
    """
    settings_obj = get_settings(db)
    template = settings_obj.pdf_template_json or {}

    text = extract_text_pdfplumber(pdf_path)

    # PENTING: trigger OCR fallback HARUS berdasarkan kualitas teks hasil
    # ekstraksi itu sendiri (kosong / terlalu pendek -> berarti PDF-nya hasil
    # scan gambar dan pdfplumber gak bisa baca apa-apa), BUKAN berdasarkan
    # `totals` dari template ringkasan (`pdf_template_json`). Dua hal itu
    # independen: template bisa aja belum di-setting atau regex-nya gak
    # match baris "TOTAL :", padahal teks isi tabel penjualan tetap
    # berhasil terbaca sempurna oleh pdfplumber. Kalau tetap pakai `totals`
    # sebagai trigger, sistem bisa salah nyangka "PDF gagal dibaca" dan
    # maksa masuk OCR padahal gak perlu sama sekali.
    if len(text.strip()) < MIN_TEXT_LENGTH:
        try:
            ocr_text = extract_text_ocr_fallback(pdf_path)
            if len(ocr_text.strip()) > len(text.strip()):
                text = ocr_text
        except Exception:
            # Kalau Tesseract error (misal bahasa 'ind' belum terinstall di
            # environment ini), JANGAN sampai seluruh request 500 error.
            # Tetap lanjut pakai apapun teks yang berhasil didapat pdfplumber
            # sebelumnya (meski kosong) daripada gagal total.
            pass

    credit_rows, debit_sales_items, computed_totals = parse_granularity_rows(text)

    # Totals utama diambil dari HASIL PARSING BARIS ITU SENDIRI -- ini sudah
    # terbukti benar dan tidak bergantung pada pdf_template_json yang sering
    # belum pernah di-setup (default {} kosong -> selalu Rp 0).
    totals = dict(computed_totals)

    # Kalau template regex memang sudah di-setup di admin settings dan
    # berhasil menemukan angka, boleh override (misal buat kasus PDF yang
    # formatnya beda dari struktur baris standar di atas).
    template_totals = parse_totals_from_text(template, text)
    for key, value in template_totals.items():
        if value:
            totals[key] = value

    return totals, text, credit_rows, debit_sales_items