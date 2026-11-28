"""Lightweight document reading (until the knowledge repositories exist, v4 §5.1): text per page with page numbers.

PDF files are read page by page (text layer only: no OCR and no table structure yet). Text and Markdown files are
one page unless they contain form feeds, which separate pages. Other formats are refused.
"""

import hashlib
from pathlib import Path

from pydantic import BaseModel, ConfigDict
from pypdf import PdfReader

SUPPORTED_SUFFIXES = {".pdf", ".txt", ".md"}


class DocumentError(ValueError):
    """The document cannot be read."""


class Document(BaseModel):
    model_config = ConfigDict(frozen=True)

    path: Path
    sha256: str
    pages: list[str]  # pages[0] is page 1


def read_document(path: Path) -> Document:
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise DocumentError(f"{path.name}: unsupported format {suffix!r} (supported: {sorted(SUPPORTED_SUFFIXES)})")
    try:
        data = path.read_bytes()
        if suffix == ".pdf":
            pages = [page.extract_text() or "" for page in PdfReader(path).pages]
        else:
            pages = data.decode("utf-8").replace("\r\n", "\n").split("\f")
    except (OSError, UnicodeDecodeError, ValueError) as e:
        raise DocumentError(f"{path.name}: {e}") from e
    if not any(p.strip() for p in pages):
        raise DocumentError(f"{path.name}: no text (scanned documents need OCR, not available yet)")
    return Document(path=path, sha256=hashlib.sha256(data).hexdigest(), pages=pages)
