"""Shared test fixtures. No Gemini API key is ever required to run these."""

import sys
from pathlib import Path

import pytest

# Make `app` and `pdf_builder` importable when pytest runs from backend/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pdf_builder import build_pdf_from_text  # noqa: E402

RESUME_TEXT = """\
Jane Doe
Senior Software Engineer | jane.doe@example.com

SUMMARY
Full-stack engineer with 7 years of professional experience building web
applications and REST APIs for high-traffic products.

EXPERIENCE
Senior Software Engineer, Northwind Systems (2021 - Present)
- Led development of a React and TypeScript dashboard used by 40,000 users.
- Designed and shipped REST API endpoints in Python with FastAPI.
- Reviewed code and mentored two junior engineers.

Software Engineer, Blue Harbor Labs (2018 - 2021)
- Built customer-facing features in JavaScript and React.
- Wrote unit tests and maintained CI pipelines with GitHub Actions.

SKILLS
JavaScript, TypeScript, React, Python, FastAPI, PostgreSQL, Git, REST APIs

EDUCATION
B.S. Computer Science, State University, 2018
"""


@pytest.fixture
def resume_text() -> str:
    return RESUME_TEXT


@pytest.fixture
def resume_pdf_bytes() -> bytes:
    """A real, valid, text-based PDF built at test time."""
    return build_pdf_from_text(RESUME_TEXT)
