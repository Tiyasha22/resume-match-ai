"""
End-to-end API tests with Gemini mocked out.

The whole point: the test suite never needs a GEMINI_API_KEY and never makes
a network call. We replace `generate_structured` — the single function that
talks to Gemini — with a fake that returns canned Pydantic objects.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.schemas.analysis import JobRequirements, Recommendations, ResumeProfile
from app.services.gemini_service import GeminiError

client = TestClient(app)


FAKE_JOB = JobRequirements(
    job_title="Senior Full-Stack Engineer",
    required_skills=["React", "TypeScript", "Python", "Kubernetes"],
    preferred_skills=["Docker", "PostgreSQL"],
    required_experience_years=5,
    responsibilities=["Design REST API endpoints", "Mentor junior engineers"],
    education_requirements=["Bachelor's in Computer Science"],
    keywords=["code review", "testing"],
)

FAKE_RESUME = ResumeProfile(
    skills=["JavaScript", "TypeScript", "React", "Python"],
    technologies=["FastAPI", "PostgreSQL", "Git"],
    experience_years=7,
    roles=["Senior Software Engineer"],
    education=["B.S. Computer Science, State University"],
    projects=["Analytics dashboard"],
    achievements=["Led a dashboard used by 40,000 users"],
)

FAKE_RECOMMENDATIONS = Recommendations(
    strengths=["Strong React and TypeScript experience"],
    experience_alignment="The role asks for 5+ years; your resume indicates about 7.",
    recommendations=["Add a bullet describing the API endpoints you built."],
    keywords=["REST API design", "code review"],
    summary="Your resume aligns well with the frontend requirements.",
)


@pytest.fixture
def mock_gemini(monkeypatch):
    """Route every Gemini call to a canned response.

    Both extraction_service and recommendation_service imported
    `generate_structured` by name, so each module's reference is patched.
    """

    async def fake(prompt, system_instruction, schema):
        return {
            JobRequirements: FAKE_JOB,
            ResumeProfile: FAKE_RESUME,
            Recommendations: FAKE_RECOMMENDATIONS,
        }[schema]

    monkeypatch.setattr("app.services.extraction_service.generate_structured", fake)
    monkeypatch.setattr("app.services.recommendation_service.generate_structured", fake)


JOB_DESCRIPTION = (
    "We are hiring a Senior Full-Stack Engineer to build customer-facing web "
    "applications. Required: 5+ years of experience, React, TypeScript, Python "
    "and Kubernetes. Nice to have: Docker and PostgreSQL. You will design REST "
    "API endpoints, review code, and mentor junior engineers."
)


def post_analyze(pdf_bytes, job_description=JOB_DESCRIPTION, filename="resume.pdf"):
    return client.post(
        "/analyze",
        files={"resume": (filename, pdf_bytes, "application/pdf")},
        data={"job_description": job_description},
    )


# --- health ----------------------------------------------------------------


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert "gemini_configured" in body
    assert "model" in body


def test_root_endpoint():
    assert client.get("/").status_code == 200


# --- happy path ------------------------------------------------------------


def test_analyze_returns_complete_analysis(mock_gemini, resume_pdf_bytes):
    response = post_analyze(resume_pdf_bytes)
    assert response.status_code == 200
    body = response.json()

    # Score is computed by Python from the mocked extractions:
    # 3 of 4 required skills found (Kubernetes missing) -> 75
    assert body["score_breakdown"]["required_skills"] == 75
    assert body["score_breakdown"]["experience"] == 100  # 7 years vs 5 required

    assert 0 <= body["score"] <= 100
    assert body["match_level"] in {
        "Excellent Match", "Strong Match", "Moderate Match",
        "Partial Match", "Low Match",
    }

    assert "Kubernetes" in body["missing_skills"]
    assert "React" in body["matching_skills"]
    assert body["matched_preferred_skills"] == ["PostgreSQL"]
    assert body["missing_preferred_skills"] == ["Docker"]

    assert body["strengths"] == FAKE_RECOMMENDATIONS.strengths
    assert body["recommendations"] == FAKE_RECOMMENDATIONS.recommendations
    assert body["keywords"] == FAKE_RECOMMENDATIONS.keywords
    assert body["summary"] == FAKE_RECOMMENDATIONS.summary
    assert body["experience_alignment"]

    assert body["job_title"] == "Senior Full-Stack Engineer"
    assert body["required_experience_years"] == 5
    assert body["candidate_experience_years"] == 7
    assert "ATS" in body["disclaimer"]
    assert sum(body["weights_used"].values()) == pytest.approx(1.0)


# --- input validation ------------------------------------------------------


def test_short_job_description_is_rejected(mock_gemini, resume_pdf_bytes):
    response = post_analyze(resume_pdf_bytes, job_description="Hiring an engineer.")
    assert response.status_code == 422
    assert "job description" in response.json()["detail"].lower()


def test_overlong_job_description_is_rejected(mock_gemini, resume_pdf_bytes):
    response = post_analyze(resume_pdf_bytes, job_description="a " * 15_000)
    assert response.status_code == 422


def test_missing_job_description_gives_readable_error(resume_pdf_bytes):
    response = client.post(
        "/analyze", files={"resume": ("r.pdf", resume_pdf_bytes, "application/pdf")}
    )
    assert response.status_code == 422
    assert "job_description" in response.json()["detail"]


def test_non_pdf_upload_is_rejected(mock_gemini):
    response = post_analyze(b"PK\x03\x04 not a pdf", filename="resume.pdf")
    assert response.status_code == 400
    assert "valid PDF" in response.json()["detail"]


def test_wrong_extension_is_rejected(mock_gemini, resume_pdf_bytes):
    response = post_analyze(resume_pdf_bytes, filename="resume.docx")
    assert response.status_code == 400
    assert "Only PDF" in response.json()["detail"]


def test_empty_file_is_rejected(mock_gemini):
    response = post_analyze(b"")
    assert response.status_code == 400


def test_oversized_file_is_rejected(mock_gemini):
    response = post_analyze(b"%PDF-" + b"x" * (6 * 1024 * 1024))
    assert response.status_code == 400
    assert "5 MB" in response.json()["detail"]


def test_scanned_pdf_gets_a_helpful_message(mock_gemini):
    from pdf_builder import build_pdf_from_text

    response = post_analyze(build_pdf_from_text("Jane Doe"))
    assert response.status_code == 400
    assert "couldn't extract text" in response.json()["detail"]


# --- Gemini failures -------------------------------------------------------


def test_extraction_failure_returns_502(monkeypatch, resume_pdf_bytes):
    async def boom(prompt, system_instruction, schema):
        raise GeminiError("The AI service is busy right now (rate limit reached).")

    monkeypatch.setattr("app.services.extraction_service.generate_structured", boom)

    response = post_analyze(resume_pdf_bytes)
    assert response.status_code == 502
    assert "rate limit" in response.json()["detail"]


def test_recommendation_failure_still_returns_the_score(monkeypatch, resume_pdf_bytes):
    """The narrative is a bonus. Losing it must not lose the analysis."""

    async def fake_extract(prompt, system_instruction, schema):
        return {JobRequirements: FAKE_JOB, ResumeProfile: FAKE_RESUME}[schema]

    async def boom(prompt, system_instruction, schema):
        raise GeminiError("The AI service is temporarily unavailable.")

    monkeypatch.setattr("app.services.extraction_service.generate_structured", fake_extract)
    monkeypatch.setattr("app.services.recommendation_service.generate_structured", boom)

    response = post_analyze(resume_pdf_bytes)
    assert response.status_code == 200
    body = response.json()
    assert body["score_breakdown"]["required_skills"] == 75
    assert body["matching_skills"]
    assert body["recommendations"] == []
    assert body["keywords"] == FAKE_JOB.keywords  # fell back to extracted keywords


def test_unexpected_error_is_not_leaked(monkeypatch, resume_pdf_bytes):
    async def explode(prompt, system_instruction, schema):
        raise RuntimeError("secret internal detail: /var/db/password")

    monkeypatch.setattr("app.services.extraction_service.generate_structured", explode)

    with pytest.raises(RuntimeError):
        # TestClient re-raises so the test can assert the handler exists;
        # in production the handler in main.py converts this to a safe 500.
        post_analyze(resume_pdf_bytes)
