"""
PDF handling: validate the upload, pull out the text, clean it up.

This runs entirely in Python with no AI involved. If this step fails, we stop
before spending a Gemini call on garbage input.
"""

import io
import re

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.core.config import settings


class PdfError(Exception):
    """Raised for any user-fixable problem with the uploaded PDF.

    The message is written to be shown directly to the user, so it must never
    contain a stack trace or library internals.
    """


def validate_upload(filename: str, content: bytes) -> None:
    """Cheap checks that run before we try to parse anything."""

    if not content:
        raise PdfError("The uploaded file is empty. Please choose a different file.")

    if len(content) > settings.max_upload_bytes:
        limit_mb = settings.max_upload_bytes / (1024 * 1024)
        actual_mb = len(content) / (1024 * 1024)
        raise PdfError(
            f"That file is {actual_mb:.1f} MB. Please upload a PDF under {limit_mb:.0f} MB."
        )

    if not filename.lower().endswith(".pdf"):
        raise PdfError("Only PDF files are supported. Please upload a .pdf file.")

    # Every real PDF starts with the bytes "%PDF-". Checking the magic number
    # catches files that were merely renamed to .pdf.
    if not content.startswith(b"%PDF-"):
        raise PdfError(
            "That file doesn't look like a valid PDF. Please upload a real PDF file."
        )


def normalize_text(raw: str) -> str:
    """Turn messy PDF text into something an LLM can read reliably.

    PDF extraction produces text with hard line breaks mid-sentence, stray
    form-feeds, ligatures and long runs of spaces used for visual layout.
    Cleaning this up meaningfully improves extraction quality.
    """

    text = raw.replace("\x00", " ").replace("\f", "\n")

    # Ligatures that pypdf leaves as single codepoints.
    for bad, good in (("ﬁ", "fi"), ("ﬂ", "fl"), (" ", " ")):
        text = text.replace(bad, good)

    # Normalise the many bullet glyphs resumes use into one character, so the
    # model sees a consistent list structure.
    text = re.sub(r"[•●▪‣⁃·]", "•", text)

    # Words split across a line break by a hyphen: "experi-\nence" -> "experience".
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)

    # Collapse horizontal whitespace runs (multi-column layouts create these).
    text = re.sub(r"[ \t]+", " ", text)

    # Trim each line, then collapse 3+ blank lines down to a paragraph break.
    text = "\n".join(line.strip() for line in text.split("\n"))
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def extract_text(content: bytes) -> str:
    """Read a validated PDF and return clean text.

    Raises PdfError for encrypted, corrupted, or image-only (scanned) PDFs.
    V1 does not do OCR, so a scanned resume is a dead end we detect and
    explain rather than silently analysing an empty string.
    """

    try:
        reader = PdfReader(io.BytesIO(content))
    except PdfReadError:
        raise PdfError(
            "We couldn't open that PDF — it may be corrupted. "
            "Try re-exporting it and uploading again."
        )
    except Exception:
        raise PdfError("We couldn't read that PDF. Please try a different file.")

    if reader.is_encrypted:
        # Some PDFs are "encrypted" with an empty owner password; that case
        # decrypts fine. A real password-protected file will fail here.
        try:
            if reader.decrypt("") == 0:
                raise PdfError(
                    "That PDF is password protected. "
                    "Please remove the password and upload it again."
                )
        except PdfError:
            raise
        except Exception:
            raise PdfError(
                "That PDF is password protected. "
                "Please remove the password and upload it again."
            )

    if len(reader.pages) == 0:
        raise PdfError("That PDF has no pages. Please upload a different file.")

    pages: list[str] = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception:
            # One unreadable page shouldn't sink an otherwise fine resume.
            pages.append("")

    text = normalize_text("\n".join(pages))

    # A text-based resume always yields well over this. Falling short means
    # the pages are images, which is the single most common upload failure.
    if len(text) < settings.min_resume_chars:
        raise PdfError(
            "We couldn't extract text from this PDF. It looks like a scanned "
            "or image-only document. Please upload a text-based PDF — for "
            "example, one exported directly from Word, Google Docs or LaTeX."
        )

    return text


def extract_resume_text(filename: str, content: bytes) -> str:
    """The one function the API route calls: validate, then extract."""
    validate_upload(filename, content)
    return extract_text(content)
