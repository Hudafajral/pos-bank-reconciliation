# from pydantic import BaseModel
# from typing import Optional, List

# class CreditSummaryResponse(BaseModel):
#     id: int
#     date: str
#     total_amount: int
#     note: Optional[str] = None

# class CreditDebtorResponse(BaseModel):
#     id: int
#     name: str
#     amount: int
#     status: str

# class PayDebtorRequest(BaseModel):
#     method: str  # CASH/DEBIT
#     amount: int
#     paid_at: str  # ISO string

# class PayDebtorResponse(BaseModel):
#     debtor_id: int
#     status: str

from pydantic import BaseModel, field_validator
from typing import Optional, Literal
from datetime import datetime
from typing import Literal


class CreditPaymentOut(BaseModel):
    id: int
    amount: int
    method: str
    paid_at: datetime
    note: Optional[str] = None
    session_id: Optional[int] = None
    method: Literal["CASH", "DEBIT"]
    session_id: int | None = None

    class Config:
        from_attributes = True


class CreditEntryOut(BaseModel):
    id: int
    nama_debitur: Optional[str] = None
    nominal_awal: int
    sisa: int
    status: str
    session_id_asal: int
    tanggal_dibuat: datetime
    tanggal_lunas: Optional[datetime] = None
    keterangan: Optional[str] = None

    class Config:
        from_attributes = True


class CreditEntryDetailOut(CreditEntryOut):
    payments: list[CreditPaymentOut] = []


class CreditSummaryOut(BaseModel):
    total_outstanding: int
    jumlah_item_outstanding: int


class CreditEntryUpdate(BaseModel):
    nama_debitur: Optional[str] = None
    keterangan: Optional[str] = None


class PayManualRequest(BaseModel):
    amount: int
    paid_at: str  # ISO string
    note: Optional[str] = None

    # Metode pembayaran manual dari frontend.
    method: Literal["CASH", "DEBIT"]
    session_id: Optional[int] = None

    @field_validator("amount")
    @classmethod
    def amount_must_be_positive(cls, v):
        if v <= 0:
            raise ValueError("amount must be > 0")
        return v

class PayManualResponse(BaseModel):
    credit_entry_id: int
    sisa: int
    status: str

