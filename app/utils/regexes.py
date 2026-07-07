import re
from typing import Optional, Match

def first_group(pattern: str, text: str) -> Optional[str]:
    m: Match | None = re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE)
    if not m:
        return None
    # prefer group 2 if regex uses (Rp)?(amount)
    if m.lastindex and m.lastindex >= 2:
        return m.group(2)
    return m.group(1) if m.lastindex else m.group(0)
