from pydantic import BaseModel
from typing import Optional, List

class CreditSummaryResponse(BaseModel):
    id: int
    date: str
    total_amount: int
    note: Optional[str] = None

class CreditDebtorResponse(BaseModel):
    id: int
    name: str
    amount: int
    status: str

class PayDebtorRequest(BaseModel):
    method: str  # CASH/DEBIT
    amount: int
    paid_at: str  # ISO string

class PayDebtorResponse(BaseModel):
    debtor_id: int
    status: str
