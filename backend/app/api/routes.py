"""
HTTP layer. This file does three things and nothing else:

  1. Accept and sanity-check the request.
  2. Call the services in order.
  3. Turn any known failure into a clean HTTP error.

All the real logic lives in app/services/. Keeping the route thin is what
makes the pipeline easy to follow and easy to test.
"""

import asyncio
import logging

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.core.config import settings
from app.schemas.analysis import AnalysisResponse
from app.services.extraction_service import (
    extract_job_requirements,
    extract_resume_profile,
)
from app.services.gemini_service import GeminiError
from app.services.matching_service import calculate_match
from app.services.pdf_service import PdfError, extract_resume_text
from app.services.recommendation_service import generate_recommendations

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/health")
async def health() -> dict:
    """Liveness check. Also reports whether the AI key is configured, which
    makes a broken deployment obvious without exposing the key itself."""
    return {
        "status": "ok",
        "gemini_configured": settings.gemini_configured,
        "model": settings.gemini_model,
    }


@router.post("/analyze", response_model=AnalysisResponse)
async def analyze(
    resume: UploadFile = File(..., description="Resume as a PDF, max 5 MB"),
    job_description: str = Form(..., description="Full job description text"),
) -> AnalysisResponse:
    """Analyse a resume against a job description.

    The pipeline, in order:

        PDF bytes
          -> pdf_service            extract + normalize text        (no AI)
          -> extraction_service     resume profile + job reqs       (Gemini x2, concurrent)
          -> matching_service       deterministic 0-100 score       (no AI)
          -> recommendation_service narrative explanation           (Gemini x1)
          -> AnalysisResponse       structured JSON
    """

    # --- 1. Validate the text input before touching the file -------------
    job_text = (job_description or "").strip()

    if len(job_text) < settings.min_job_description_chars:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Please paste a fuller job description "
                f"(at least {settings.min_job_description_chars} characters)."
            ),
        )
    if len(job_text) > settings.max_job_description_chars:
        raise HTTPException(
            status_code=422,
            detail=(
                f"That job description is very long. Please paste at most "
                f"{settings.max_job_description_chars:,} characters."
            ),
        )

    # --- 2. Read and extract the PDF -------------------------------------
    try:
        content = await resume.read()
    except Exception:
        raise HTTPException(
            status_code=400, detail="We couldn't read the uploaded file. Please try again."
        )

    try:
        resume_text = extract_resume_text(resume.filename or "resume.pdf", content)
    except PdfError as exc:
        # PdfError messages are written for end users, so they pass straight through.
        raise HTTPException(status_code=400, detail=str(exc))

    # --- 3. Two Gemini extractions, run concurrently ---------------------
    # They are independent, so waiting for them one after the other would
    # double the user's wait for no reason.
    try:
        resume_profile, job_requirements = await asyncio.gather(
            extract_resume_profile(resume_text),
            extract_job_requirements(job_text),
        )
    except GeminiError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    # --- 4. Deterministic scoring in plain Python ------------------------
    match = calculate_match(job_requirements, resume_profile, resume_text)

    # --- 5. Final Gemini call: explain the result ------------------------
    # If this fails we still have a complete, valid score, so we degrade
    # gracefully rather than throwing the whole analysis away.
    try:
        narrative = await generate_recommendations(
            job_requirements, resume_profile, match, resume_text
        )
        strengths = narrative.strengths
        experience_alignment = narrative.experience_alignment
        recommendations = narrative.recommendations
        keywords = narrative.keywords
        summary = narrative.summary
    except GeminiError as exc:
        logger.warning("Recommendation step failed, returning score only: %s", exc)
        strengths = []
        experience_alignment = (
            "The written analysis couldn't be generated this time, but your "
            "match score and skill breakdown below are complete."
        )
        recommendations = []
        # Still useful: the job's own keywords, straight from extraction.
        keywords = job_requirements.keywords[:10]
        summary = ""

    # --- 6. Assemble the response ----------------------------------------
    return AnalysisResponse(
        score=match.score,
        match_level=match.match_level,
        score_breakdown=match.breakdown,
        weights_used=match.weights_used,
        matching_skills=match.matching_skills,
        missing_skills=match.missing_skills,
        matched_preferred_skills=match.matched_preferred_skills,
        missing_preferred_skills=match.missing_preferred_skills,
        strengths=strengths,
        experience_alignment=experience_alignment,
        recommendations=recommendations,
        keywords=keywords,
        summary=summary,
        job_title=job_requirements.job_title,
        required_experience_years=job_requirements.required_experience_years,
        candidate_experience_years=resume_profile.experience_years,
        resume_roles=resume_profile.roles[:5],
    )
