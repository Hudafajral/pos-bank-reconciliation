import re

def parse_idr_to_int(s: str) -> int:
    if s is None:
        return 0
    s = s.strip()
    s = s.replace("Rp", "").replace("rp", "").replace(" ", "")
    s = s.replace(".", "").replace(",", "")
    s = re.sub(r"[^0-9]", "", s)
    return int(s) if s else 0

def format_idr(n: int) -> str:
    return f"Rp {n:,}".replace(",", ".")
