"""PDF validation, page-level text extraction (PyMuPDF), cleaning and chunking."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

MAX_PAGES = 600


class DocumentError(ValueError):
    pass


@dataclass
class Page:
    page: int          # 1-based page number
    text: str


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    file_name: str
    page_start: int
    page_end: int
    text: str


def validate_pdf(data: bytes, file_name: str, max_mb: float) -> None:
    if not file_name.lower().endswith(".pdf"):
        raise DocumentError("Only PDF files are accepted.")
    if len(data) == 0:
        raise DocumentError("The file is empty.")
    if len(data) > max_mb * 1024 * 1024:
        raise DocumentError(f"File exceeds the {max_mb:.0f} MB upload limit.")
    if not data[:1024].lstrip().startswith(b"%PDF"):
        raise DocumentError("File content is not a PDF (missing %PDF header).")


def extract_pages(data: bytes) -> list[Page]:
    import pymupdf

    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise DocumentError(f"Could not open PDF: {exc}") from exc
    if doc.needs_pass:
        raise DocumentError("Encrypted PDFs are not supported.")
    if doc.page_count > MAX_PAGES:
        raise DocumentError(f"PDF has {doc.page_count} pages (limit {MAX_PAGES}).")
    pages = [Page(i + 1, clean_text(p.get_text("text"))) for i, p in enumerate(doc)]
    doc.close()
    if not any(p.text.strip() for p in pages):
        raise DocumentError("No extractable text found (scanned PDFs need OCR, which is not included).")
    return pages


def clean_text(text: str) -> str:
    text = text.replace(" ", " ").replace("\x00", "")
    text = re.sub(r"-\n(\w)", r"\1", text)          # de-hyphenate line breaks
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def doc_id_for(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def chunk_pages(pages: list[Page], doc_id: str, file_name: str, chunk_words: int = 450,
                overlap_words: int = 80) -> list[Chunk]:
    """Word-window chunks (~450 words ≈ 600 tokens) with overlap, built inside each page so that every
    chunk (and every sentence quoted from it) maps to exactly one page for citations."""
    chunks: list[Chunk] = []
    step = max(chunk_words - overlap_words, 1)
    for p in pages:
        words = p.text.split()
        i = 0
        while i < len(words):
            text = " ".join(words[i: i + chunk_words])
            chunks.append(Chunk(f"{doc_id}-{len(chunks)}", doc_id, file_name, p.page, p.page, text))
            if i + chunk_words >= len(words):
                break
            i += step
    return chunks
