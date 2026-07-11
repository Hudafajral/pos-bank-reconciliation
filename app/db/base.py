from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass

# from app.models.user import User
# from app.models.session import ValidationSession
# from app.models.credit import CreditEntry, CreditPayment
# from app.models.audit import AuditLog          # <-- Pastikan ini ada
# from app.models.settings import Settings        # <-- Pastikan ini ada
# from app.models.validation_result import ValidationResult  # <-- Pastikan ini ada
# from app.models.cash_transaction import CashTransaction
# from app.models.pdf_report import PdfReport
# from app.models.transfer_entry import TransferEntry
# from app.models.transfer_image import TransferImage