"""
Application configuration.

Everything that might differ between local development and production lives
here, and it is all read from environment variables. Nothing secret is ever
hard-coded in the source.
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel

# Load backend/.env into the environment before any setting is read.
# `override=False` means a real environment variable always wins, which is
# what you want in production: Vercel injects the key directly and there is
# no .env file there at all.
load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)


class Settings(BaseModel):
    """Runtime settings, loaded once at import time."""

    # --- Gemini ---------------------------------------------------------
    # The API key is required for real analysis but intentionally NOT
    # required to import this module, so the test suite can run without one.
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")

    # Model id. Overridable so the model can be swapped without a code change.
    #
    # gemini-3.5-flash is the default because it was the most reliable and the
    # fastest of the current Flash models when this was benchmarked (Aug 2026):
    # 3/3 successful structured extractions at ~4.6s each, versus ~14s for
    # gemini-3.6-flash and a consistent 503 "high demand" from the newly
    # released gemini-3.7-flash. Speed matters here because the whole request
    # has to finish inside the host's function timeout.
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")

    # --- Uploads --------------------------------------------------------
    max_upload_bytes: int = int(os.getenv("MAX_UPLOAD_BYTES", 5 * 1024 * 1024))  # 5 MB

    # A resume with less text than this almost certainly failed to extract
    # properly (e.g. a scanned/image-only PDF).
    min_resume_chars: int = int(os.getenv("MIN_RESUME_CHARS", 200))

    # Guard against someone pasting an entire careers page.
    min_job_description_chars: int = int(os.getenv("MIN_JOB_DESCRIPTION_CHARS", 100))
    max_job_description_chars: int = int(os.getenv("MAX_JOB_DESCRIPTION_CHARS", 20_000))

    # Very long resumes are truncated before being sent to Gemini to keep
    # latency and token cost predictable.
    max_resume_chars_to_model: int = int(os.getenv("MAX_RESUME_CHARS_TO_MODEL", 30_000))

    # --- CORS -----------------------------------------------------------
    # Comma-separated list of origins allowed to call this API.
    # "*" is fine here because the API is public and stateless (no cookies,
    # no auth), but you can lock it down to your Vercel domain in production.
    allowed_origins: str = os.getenv("ALLOWED_ORIGINS", "*")

    @property
    def origins_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key)


settings = Settings()
