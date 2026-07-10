import sqlite3


connection = sqlite3.connect("dev.db")

cursor = connection.execute(
    """
    UPDATE credit_payments
    SET method = 'OCR_MATCH'
    WHERE note LIKE 'Auto-matched via Exact Pelunasan OCR:%'
    """
)

connection.commit()

print(f"{cursor.rowcount} pembayaran OCR lama berhasil diperbarui.")

connection.close()