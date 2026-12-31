import unicodedata
from dataclasses import dataclass
from pathlib import PureWindowsPath
from typing import BinaryIO

import pymupdf

from backend.config import Settings
from backend.errors import Problem, too_large
from backend.ingestion.text import clean_text


@dataclass(frozen=True, slots=True)
class Page:
    number: int
    raw_text: str
    text: str


@dataclass(frozen=True, slots=True)
class ParsedPDF:
    metadata: dict[str, str | None]
    pages: list[Page]


def validate_upload(filename: str, content_type: str, stream: BinaryIO, limit: int) -> bytes:
    if not filename.lower().endswith(".pdf"):
        raise Problem(415, "extension", "A .pdf filename is required.")
    # Windows also reserves device names with extensions, e.g. CON.notes.pdf.
    if (
        not filename[:-4].strip(" .")
        or PureWindowsPath(filename).is_reserved()
        or len(filename.encode("utf-16-le")) > 510
        or any(c in '/\\:*?"<>|' or unicodedata.category(c) in {"Cc", "Cf"} for c in filename)
    ):
        raise Problem(400, "filename", "Use a plain filename without path components.")
    if content_type.partition(";")[0].strip().lower() not in {
        "application/pdf",
        "application/octet-stream",
    }:
        raise Problem(415, "media_type", "Use a PDF file with a supported media type.")
    data = stream.read(limit + 1)
    if len(data) > limit:
        raise too_large()
    if not data:
        raise Problem(400, "empty_file", "The uploaded file is empty.")
    if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-1024:]:
        raise Problem(422, "invalid_pdf", "The PDF signature or end marker is missing.")
    return data


def extract(data: bytes, cfg: Settings) -> ParsedPDF:
    try:
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            if pdf.needs_pass:
                raise Problem(422, "encrypted_pdf", "Provide an unlocked PDF.")
            if not pdf.is_pdf or not pdf.page_count:
                raise Problem(422, "invalid_pdf", "The file contains no PDF pages.")
            if pdf.page_count > cfg.max_pages:
                raise Problem(413, "page_limit", "The PDF exceeds the configured page limit.")
            pages = []
            total = 0
            for number, page in enumerate(pdf, start=1):
                raw = page.get_text("text", sort=True)
                total += len(raw)
                if len(raw) > cfg.max_page_chars or total > cfg.max_text_chars:
                    raise Problem(413, "text_limit", "The PDF exceeds the extracted text limit.")
                pages.append(Page(number, raw, clean_text(raw)))
            if not any(page.text for page in pages):
                raise Problem(422, "no_text", "No text found. Image-only PDFs require OCR.")
            return ParsedPDF(dict(pdf.metadata or {}), pages)
    except (pymupdf.FileDataError, RuntimeError, ValueError) as exc:
        raise Problem(422, "invalid_pdf", "The PDF could not be read.") from exc
