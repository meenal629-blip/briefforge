"""Text normalisation: split raw client text into line-referenced sentences."""
import re
import uuid

BULLET = re.compile(r"^\s*(?:[-*•–—]+|\d{1,2}[.)])\s+")
WHATSAPP = re.compile(
    r"^\[?\d{1,2}[/.]\d{1,2}[/.]\d{2,4},?\s*\d{1,2}:\d{2}(?::\d{2})?\s*(?:[AaPp][Mm])?\]?\s*[-–]?\s*[^:\n]{1,30}:\s*"
)
GREETING = re.compile(
    r"^(?:hi|hello|hey|dear|good\s(?:morning|afternoon|evening))(?:\s+[A-Za-z]+){0,2}\s*[,.!:]\s*", re.I
)
CLOSING = re.compile(
    r"^(?:thanks|thank you|regards|best regards|kind regards|warm regards|cheers|sincerely|"
    r"looking forward|let me know|please let me know|hope you)\b",
    re.I,
)
SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"“(])")


def uid(prefix: str) -> str:
    return f"{prefix}{uuid.uuid4().hex[:6]}"


def norm(s: str) -> str:
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", s).strip().lower()


def sentences(text: str) -> list[dict]:
    """Return [{text, line, bullet}] where `text` is always a verbatim substring of its source line."""
    out: list[dict] = []
    for i, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        line = WHATSAPP.sub("", line, count=1)
        bullet = bool(BULLET.match(line))
        line = BULLET.sub("", line, count=1)
        line = GREETING.sub("", line, count=1).strip()
        for part in SPLIT.split(line):
            part = part.strip()
            if len(part.split()) < 3 and not re.search(r"\d", part):
                continue  # drop fragments, but keep short facts such as "Budget: ₹18,00,000."
            if CLOSING.match(part) and len(part.split()) < 12:
                continue
            out.append({"text": part, "line": i, "bullet": bullet})
    return out


def locate(quote: str, text: str) -> int | None:
    """1-based line number whose text contains `quote`, else None."""
    q = norm(quote)
    if not q:
        return None
    for i, line in enumerate(text.splitlines(), start=1):
        if q in norm(line):
            return i
    return None


def quote_exists(quote: str, text: str) -> bool:
    q = norm(quote)
    return bool(q) and q in norm(text)
