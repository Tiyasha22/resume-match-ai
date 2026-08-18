"""
Pydantic models = the contract for every piece of structured data in this app.

There are three groups here:

1. Extraction models  (JobRequirements, ResumeProfile)
   These are handed to Gemini as a JSON schema. Gemini is required to answer
   in exactly this shape, and we re-validate the answer on the way back.

2. Scoring models     (ScoreBreakdown, MatchResult)
   Produced by plain Python in matching_service.py. No AI involved.

3. Response models    (AnalysisResponse, Recommendations)
   What the frontend actually receives.
"""

from typing import Literal, Optional

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# 1. What Gemini extracts
# ---------------------------------------------------------------------------


class JobRequirements(BaseModel):
    """Structured view of a job description."""

    job_title: Optional[str] = Field(
        default=None, description="The job title, if stated."
    )
    required_skills: list[str] = Field(
        default_factory=list,
        description=(
            "Hard skills, tools and technologies the job treats as mandatory "
            "('required', 'must have', 'you have'). Short names only, e.g. 'React'."
        ),
    )
    preferred_skills: list[str] = Field(
        default_factory=list,
        description=(
            "Skills framed as optional: 'nice to have', 'preferred', 'bonus', "
            "'a plus'. Never duplicate an item already in required_skills."
        ),
    )
    required_experience_years: Optional[float] = Field(
        default=None,
        description=(
            "Minimum years of professional experience stated. For a range like "
            "'3-5 years' use the lower bound. Null if not stated."
        ),
    )
    responsibilities: list[str] = Field(
        default_factory=list,
        description="Core day-to-day responsibilities, one short phrase each.",
    )
    education_requirements: list[str] = Field(
        default_factory=list,
        description="Stated education requirements, e.g. \"Bachelor's in Computer Science\".",
    )
    keywords: list[str] = Field(
        default_factory=list,
        description=(
            "Domain terms the description emphasises that are not already "
            "listed as skills, e.g. 'microservices', 'CI/CD', 'agile'."
        ),
    )


class ResumeProfile(BaseModel):
    """Structured view of a resume."""

    skills: list[str] = Field(
        default_factory=list,
        description="Skills explicitly claimed in the resume. Short names only.",
    )
    technologies: list[str] = Field(
        default_factory=list,
        description=(
            "Concrete technologies, languages, frameworks and tools named "
            "anywhere in the resume, including inside job or project bullets."
        ),
    )
    experience_years: Optional[float] = Field(
        default=None,
        description=(
            "Total years of professional experience, estimated from employment "
            "dates only. Null if dates are missing or too ambiguous to total up. "
            "Do not count internships or education as professional experience."
        ),
    )
    roles: list[str] = Field(
        default_factory=list,
        description="Job titles held, most recent first.",
    )
    education: list[str] = Field(
        default_factory=list,
        description="Degrees and institutions, e.g. 'B.S. Computer Science, Rutgers'.",
    )
    projects: list[str] = Field(
        default_factory=list,
        description="Named projects with a one-line description of each.",
    )
    achievements: list[str] = Field(
        default_factory=list,
        description=(
            "Notable accomplishment bullets, quoted or lightly paraphrased "
            "from the resume. Used as evidence for the strengths section."
        ),
    )


# ---------------------------------------------------------------------------
# 2. What Python computes
# ---------------------------------------------------------------------------


class ScoreBreakdown(BaseModel):
    """The four sub-scores that combine into the final number. Each is 0-100."""

    required_skills: int
    preferred_skills: int
    experience: int
    role_alignment: int


class SkillMatch(BaseModel):
    """One skill from the job description and how it fared against the resume."""

    skill: str
    found: bool
    # When found, the resume wording that matched (e.g. job said "JS",
    # resume said "JavaScript"). Useful for explaining the match.
    matched_via: Optional[str] = None
    importance: Literal["required", "preferred"]


class MatchResult(BaseModel):
    """Full output of the deterministic matching engine."""

    score: int
    match_level: str
    breakdown: ScoreBreakdown
    # Weights actually used. They differ from the defaults when a category
    # had no data to score (see matching_service for why).
    weights_used: dict[str, float]
    matching_skills: list[str]
    missing_skills: list[str]
    matched_preferred_skills: list[str]
    missing_preferred_skills: list[str]
    skill_details: list[SkillMatch]
    experience_gap_years: Optional[float] = None


# ---------------------------------------------------------------------------
# 3. What Gemini writes, and what the frontend receives
# ---------------------------------------------------------------------------


class Recommendations(BaseModel):
    """The narrative half of the analysis. Generated by Gemini."""

    strengths: list[str] = Field(
        default_factory=list,
        description=(
            "3-5 specific strengths, each tied to concrete evidence in the "
            "resume and to something the job asks for."
        ),
    )
    experience_alignment: str = Field(
        default="",
        description=(
            "2-3 sentences comparing the candidate's experience to what the "
            "job asks for. If the resume does not make the total clear, say so."
        ),
    )
    recommendations: list[str] = Field(
        default_factory=list,
        description=(
            "4-6 concrete, actionable resume edits. Each names the specific "
            "resume section to change and what to add. Never suggest claiming "
            "a skill or experience the resume does not support."
        ),
    )
    keywords: list[str] = Field(
        default_factory=list,
        description=(
            "5-10 terms from the job description worth including if, and only "
            "if, they truthfully describe the candidate's experience."
        ),
    )
    summary: str = Field(
        default="",
        description="2-4 sentences summarising overall alignment, strengths and gaps.",
    )


class AnalysisResponse(BaseModel):
    """The single JSON object returned by POST /analyze."""

    score: int
    match_level: str
    score_breakdown: ScoreBreakdown
    weights_used: dict[str, float]

    matching_skills: list[str]
    missing_skills: list[str]
    matched_preferred_skills: list[str]
    missing_preferred_skills: list[str]

    strengths: list[str]
    experience_alignment: str
    recommendations: list[str]
    keywords: list[str]
    summary: str

    # Echoed back so the UI can show what the model actually understood.
    # Being able to see this is what makes the score explainable.
    job_title: Optional[str] = None
    required_experience_years: Optional[float] = None
    candidate_experience_years: Optional[float] = None
    resume_roles: list[str] = Field(default_factory=list)

    disclaimer: str = (
        "Match scores are estimates based on the information provided and do "
        "not represent an employer's ATS or hiring decision."
    )


class ErrorResponse(BaseModel):
    """Consistent error shape so the frontend can always read `detail`."""

    detail: str
