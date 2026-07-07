from __future__ import annotations

from typing import Dict, List, Tuple
import re
import pdfplumber
from sqlalchemy.orm import Session

from app.services.ocr_service import configure_tesseract
from app.utils.money import parse_idr_to_int
from app.services.template_service import get_settings


# =============================
# TEXT EXTRACTION
# =============================

def extract_text_pdfplumber(pdf_path: str) -> str:
    text_parts: List[str] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            t = page.extract_text() or ""
            text_parts.append(t)
    return "\n".join(text_parts)


def extract_text_ocr_fallback(pdf_path: str) -> str:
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
            thr = cv2.adaptiveThreshold(
                gray,
                255,
                cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY,
                31,
                2
            )
            pil = Image.fromarray(thr)
            t = pytesseract.image_to_string(pil, lang="eng")
            text_parts.append(t)

    return "\n".join(text_parts)


# =============================
# PARSING TOTALS
# =============================

def parse_totals_from_text(template: dict, text: str) -> Dict[str, int]:
    total_lines = re.findall(
        r"^TOTAL\s*:.*$",
        text,
        flags=re.IGNORECASE | re.MULTILINE
    )
    if not total_lines:
        return {
            "total_sales_pdf": 0,
            "total_tunai_pdf": 0,
            "total_kredit_pdf": 0,
            "total_debit_pdf": 0,
        }

    line = total_lines[-1].strip()
    numbers = re.findall(r"\d[\d\.,]*", line)

    if len(numbers) < 5:
        return {
            "total_sales_pdf": 0,
            "total_tunai_pdf": 0,
            "total_kredit_pdf": 0,
            "total_debit_pdf": 0,
        }

    total_sales_s = numbers[0]
    tunai_s = numbers[1]
    kredit_s = numbers[2]
    debit_s = numbers[3]

    return {
        "total_sales_pdf": parse_idr_to_int(total_sales_s),
        "total_tunai_pdf": parse_idr_to_int(tunai_s),
        "total_kredit_pdf": parse_idr_to_int(kredit_s),
        "total_debit_pdf": parse_idr_to_int(debit_s),
    }


# =============================
# CREDIT TABLE PARSING (UPDATED!)
# =============================

def parse_credit_table(template: dict, text: str) -> List[dict]:
    """
    Logika Paling Sederhana:
    Hapus semua newline agar teks menyatu, lalu cari teks apa saja yang diakhiri 
    oleh nominal uang di kolom kredit (posisi ketiga dari belakang).
    """
    out: List[dict] = []
    debtors: List[dict] = []
    report_date = "2026-07-06"

    # Satukan semua teks menjadi satu baris panjang agar kebal pecah baris
    flat_text = " ".join(text.split())

    # Ambil baris transaksi berdasarkan pola 3 angka di ujung belakang
    # Contoh match: ALAMANDA A6 27 130.000 0 130.000 0 0
    # Kita ambil nama pelanggan dan nominal kreditnya
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
            
        line_lower = line.lower()
        if "pelanggan" in line_lower or "total" in line_lower or "kasir" in line_lower:
            continue
        if "admin" in line_lower or ("/" in line and ":" in line):
            continue

        # Cari semua angka di baris ini
        numbers = re.findall(r'\b\d[\d\.]*\b', line)
        
        # Jika ada minimal 4 angka, berarti ini baris transaksi data pelanggan
        if len(numbers) >= 4:
            # Kolom kredit selalu berada di posisi angka ke-3 dari belakang (-3)
            kredit_str = numbers[-3]
            kredit_amount = parse_idr_to_int(kredit_str)
            
            if kredit_amount > 0:
                # Nama pelanggan adalah semua teks di sebelah kiri angka nominal pertama bisnis (index -5)
                try:
                    first_money_str = numbers[-5]
                    first_money_idx = line.find(first_money_str)
                    nama_pelanggan = line[:first_money_idx].strip()
                except Exception:
                    nama_pelanggan = ""
                
                # Jika potongan nama kosong atau ini baris angka UMUM/CASH pecahan
                if not nama_pelanggan or "umum" in line_lower or "cash" in line_lower:
                    nama_pelanggan = "UMUM/CASH"

                debtors.append({
                    "name": nama_pelanggan,
                    "amount": kredit_amount
                })

    if debtors:
        total_kredit = sum(d["amount"] for d in debtors)
        out.append({
            "date": report_date,
            "total_amount": total_kredit,
            "note": "Auto-parsed via Simple Credit Matcher",
            "debtors": debtors
        })
        
    return out
# =============================
# MAIN ENTRY
# =============================

def extract_pdf_report(db: Session, pdf_path: str) -> Tuple[dict, str, list]:
    settings_obj = get_settings(db)
    template = settings_obj.pdf_template_json or {}

    text = extract_text_pdfplumber(pdf_path)
    totals = parse_totals_from_text(template, text)

    if (
        totals.get("total_sales_pdf", 0) == 0
        and totals.get("total_tunai_pdf", 0) == 0
        and totals.get("total_debit_pdf", 0) == 0
        and totals.get("total_kredit_pdf", 0) == 0
    ):
        text = extract_text_ocr_fallback(pdf_path)
        totals = parse_totals_from_text(template, text)

    credit_rows = parse_credit_table(template, text)
    return totals, text, credit_rows