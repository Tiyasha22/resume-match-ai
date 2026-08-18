"""PDF validation and text extraction. Pure Python — no AI involved."""

import pytest

from app.services.pdf_service import (
    PdfError,
    extract_resume_text,
    extract_text,
    normalize_text,
    validate_upload,
)
from pdf_builder import build_pdf_from_text


# --- validation ------------------------------------------------------------


def test_valid_pdf_passes_validation(resume_pdf_bytes):
    validate_upload("resume.pdf", resume_pdf_bytes)  # must not raise


def test_empty_file_is_rejected():
    with pytest.raises(PdfError, match="empty"):
        validate_upload("resume.pdf", b"")


def test_oversized_file_is_rejected():
    six_mb = b"%PDF-" + b"x" * (6 * 1024 * 1024)
    with pytest.raises(PdfError, match="under 5 MB"):
        validate_upload("resume.pdf", six_mb)


def test_non_pdf_extension_is_rejected(resume_pdf_bytes):
    with pytest.raises(PdfError, match="Only PDF"):
        validate_upload("resume.docx", resume_pdf_bytes)


def test_file_renamed_to_pdf_is_rejected():
    """A .docx renamed to .pdf has the wrong magic number."""
    with pytest.raises(PdfError, match="doesn't look like a valid PDF"):
        validate_upload("resume.pdf", b"PK\x03\x04 this is really a zip")


# --- extraction ------------------------------------------------------------


def test_extracts_text_from_real_pdf(resume_pdf_bytes):
    text = extract_resume_text("resume.pdf", resume_pdf_bytes)
    assert "Jane Doe" in text
    assert "FastAPI" in text
    assert "PostgreSQL" in text


def test_corrupted_pdf_is_rejected():
    with pytest.raises(PdfError):
        extract_text(b"%PDF-1.4\nthis is not actually a pdf body at all")


def test_image_only_pdf_gets_helpful_message():
    """A PDF with no extractable text stands in for a scanned resume."""
    blank = build_pdf_from_text("")
    with pytest.raises(PdfError, match="couldn't extract text"):
        extract_text(blank)


def test_pdf_with_too_little_text_is_rejected():
    tiny = build_pdf_from_text("Jane Doe")
    with pytest.raises(PdfError, match="scanned or image-only"):
        extract_text(tiny)


# --- normalization ---------------------------------------------------------


def test_normalize_collapses_whitespace_and_blank_lines():
    assert normalize_text("Hello     world") == "Hello world"
    assert normalize_text("A\n\n\n\n\nB") == "A\n\nB"


def test_normalize_rejoins_hyphenated_line_breaks():
    assert normalize_text("experi-\nence") == "experience"


def test_normalize_unifies_bullet_glyphs():
    assert normalize_text("● one\n▪ two") == "• one\n• two"
