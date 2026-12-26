"""Turn an uploaded client file into plain text for analysis (PDF, TXT, MD)."""
import io
import re

MAX_BYTES = 6 * 1024 * 1024
MAX_PAGES = 60
MAX_CHARS = 20000


class FileError(ValueError):
    pass


def _clean_pdf_text(t: str) -> str:
    t = t.replace("\r", "\n").replace("\x00", "")
    t = re.sub(r"(\w)-\n(\w)", r"\1\2", t)          # re-join words hyphenated across lines
    t = re.sub(r"[ \t\u00a0]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    # Single line breaks inside a paragraph become spaces so sentences stay whole; keep bullets and blank lines.
    lines = [ln.strip() for ln in t.split("\n")]
    out: list[str] = []
    for ln in lines:
        if not ln:
            out.append("")
        elif (out and out[-1] and len(out[-1]) >= 45 and not re.match(r"^([-*•–—]|\d{1,2}[.)])\s", ln)
              and not re.search(r"[.!?:]$", out[-1])):
            # a long line with no full stop is a wrapped paragraph; a short one is a heading, so keep it apart
            out[-1] += " " + ln
        else:
            out.append(ln)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def pdf_to_text(data: bytes) -> tuple[str, int]:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                if not reader.decrypt(""):
                    raise FileError("This PDF is password protected. Remove the password and upload it again.")
            except FileError:
                raise
            except Exception as e:  # noqa: BLE001
                raise FileError("This PDF is password protected. Remove the password and upload it again.") from e
        pages = reader.pages
        total = len(pages)
        chunks = []
        for page in list(pages)[:MAX_PAGES]:
            chunks.append(page.extract_text() or "")
    except FileError:
        raise
    except (PdfReadError, ValueError, KeyError, OSError) as e:
        raise FileError("This file could not be read as a PDF.") from e
    text = _clean_pdf_text("\n\n".join(chunks))
    if len(text) < 15:
        raise FileError("No selectable text found. This looks like a scanned PDF (images only). "
                        "Paste the text instead, or run OCR on the file first.")
    return text, total


def extract(filename: str, data: bytes) -> dict:
    if len(data) > MAX_BYTES:
        raise FileError("File is too large (limit 6 MB).")
    name = (filename or "").lower()
    pages = None
    if name.endswith(".pdf") or data[:5] == b"%PDF-":
        text, pages = pdf_to_text(data)
    elif name.endswith((".txt", ".md", ".markdown", ".text")):
        for enc in ("utf-8-sig", "utf-16", "latin-1"):
            try:
                text = data.decode(enc)
                break
            except UnicodeError:
                continue
        text = text.replace("\x00", "").strip()
    else:
        raise FileError("Unsupported file type. Upload a PDF, .txt or .md file.")
    if not text.strip():
        raise FileError("The file is empty.")
    truncated = len(text) > MAX_CHARS
    return {"text": text[:MAX_CHARS], "truncated": truncated, "chars": len(text), "pages": pages}
