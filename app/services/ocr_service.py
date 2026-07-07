import os
from typing import Tuple, Optional
import cv2
import numpy as np
import pytesseract
from PIL import Image
from app.core.config import settings
from app.utils.money import parse_idr_to_int

def configure_tesseract():
    if settings.TESSERACT_CMD:
        pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD

def preprocess_image_for_ocr(image_path: str) -> np.ndarray:
    img = cv2.imread(image_path)
    if img is None:
        raise ValueError("Cannot read image")

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray = cv2.bilateralFilter(gray, 9, 75, 75)
    thr = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                cv2.THRESH_BINARY, 31, 2)
    # dilate a bit to help text
    kernel = np.ones((2, 2), np.uint8)
    thr = cv2.dilate(thr, kernel, iterations=1)
    return thr

def ocr_text(image_path: str) -> str:
    configure_tesseract()
    processed = preprocess_image_for_ocr(image_path)
    pil = Image.fromarray(processed)
    text = pytesseract.image_to_string(pil, lang="eng")
    return text

def extract_amount_from_text(text: str) -> Tuple[Optional[int], float]:
    # cari kandidat nominal, ambil terbesar (umumnya total transfer paling besar)
    candidates = []
    for token in text.replace("\n", " ").split(" "):
        token = token.strip()
        if any(ch.isdigit() for ch in token) and len(token) >= 3:
            n = parse_idr_to_int(token)
            if n >= 1000:
                candidates.append(n)
    if not candidates:
        return None, 0.0
    return max(candidates), 0.6  # confidence dummy sederhana (MVP)

def ocr_amount_from_image(image_path: str) -> Tuple[Optional[int], float, str]:
    text = ocr_text(image_path)
    amount, conf = extract_amount_from_text(text)
    return amount, conf, text

# def ocr_text_from_image(image_path: str) -> str:
#     """
#     OCR full text dari gambar (mutasi BCA).
#     """
#     configure_tesseract()
#     from PIL import Image
#     import pytesseract

#     img = Image.open(image_path)
#     return pytesseract.image_to_string(img, lang="eng")

def ocr_text_from_image(image_path: str) -> str:
    """
    OCR full text adaptif dengan pra-pemrosesan Binarization.
    Membuat teks mutasi KlikBCA menjadi hitam pekat di atas latar putih bersih
    sehingga akurasi pembacaan regex parser meningkat drastis.
    """
    configure_tesseract()
    
    # 1. Baca gambar asli menggunakan OpenCV
    img = cv2.imread(image_path)
    if img is None:
        raise ValueError("Cannot read image")

    height, width = img.shape[:2]
    
    # 2. LOGIKA ADAPTIF: Perbesar gambar hanya jika layarnya panjang
    if height > (width * 1.8):
        img = cv2.resize(img, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    
    # 3. PROSES BINARIZATION (Pembersih Latar & Penebal Teks)
    # Ubah ke Grayscale (Abu-abu)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    
    # Gunakan OTSU Thresholding untuk memisahkan warna font biru tua dengan background secara tegas
    # Teks akan dipaksa menjadi hitam murni (0) dan background menjadi putih murni (255)
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    
    # 4. Konversi ke PIL Image agar dibaca optimal oleh pytesseract
    pil = Image.fromarray(thresh)
    
    # 5. Jalankan OCR dengan konfigurasi psm 6 (Asumsi blok teks seragam)
    custom_config = r'--psm 6'
    return pytesseract.image_to_string(pil, lang="eng", config=custom_config)