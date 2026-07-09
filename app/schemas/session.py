from pydantic import BaseModel
from typing import Optional, List, Dict, Any

class CreateSessionRequest(BaseModel):
    report_date: str  # YYYY-MM-DD

class SessionResponse(BaseModel):
    id: int
    report_date: str
    status: str
    created_at: str

class PdfUploadResponse(BaseModel):
    totals: Dict[str, Any]
    extracted_text_preview: str

class TransferImageResponse(BaseModel):
    id: int
    extracted_amount: Optional[int]
    ocr_confidence: Optional[float]
    file_path: str

class CashTxItem(BaseModel):
    type: str  # IN/OUT
    amount: int
    note: Optional[str] = None

class CashTxRequest(BaseModel):
    items: List[CashTxItem]

class ValidationRunResponse(BaseModel):
    debit_pdf: int
    debit_ss: int
    tunai_pdf: int
    tunai_input_net: int
    debit_diff: int
    tunai_diff: int
    is_valid: bool
    # BARU: selisih debit final setelah piutang yang match otomatis dianggap lunas
    debit_diff_setelah_piutang: int = 0

class SessionDetailResponse(BaseModel):
    session: SessionResponse
    pdf_totals: Optional[Dict[str, Any]] = None
    transfer_sum: int = 0
    cash_net: int = 0
    validation: Optional[ValidationRunResponse] = None