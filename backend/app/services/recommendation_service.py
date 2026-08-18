"""
Gemini call #3: write the human-readable half of the analysis.

By the time this runs, the score already exists. This call is deliberately
given the computed numbers and the concrete matched/missing skill lists, so
its job is to *explain* a decision Python already made rather than to make one.

That ordering is what stops the narrative from contradicting the score.
"""

from app.core.config import settings
from app.schemas.analysis import (
    JobRequirements,
    MatchResult,
    Recommendations,
    ResumeProfile,
)
from app.services.gemini_service import generate_structured

RECOMMENDATION_SYSTEM_INSTRUCTION = """\
You are an experienced technical resume reviewer. You give specific, honest, \
useful feedback.

Hard safety rules — these override everything else:
- Never tell the candidate to claim a skill, tool, employer, degree or year of \
experience that the resume does not support. Suggest better *presentation* of \
real experience, never fabrication.
- Never predict hiring outcomes, interview chances or ATS behaviour.
- Never state that the candidate lacks a skill. The resume may simply not \
mention it. Say "not found in your resume" or "isn't clearly represented".
- Never invent details about the candidate's background. If the resume is \
unclear on something, say that it is unclear.

Quality rules:
- Every recommendation must name a specific place in the resume and a specific \
change. Bad: "Add more keywords." Good: "Your projects section lists FastAPI \
but doesn't say what the API did — add one bullet naming the endpoints you \
built and who consumed them."
- Ground strengths in evidence that is actually in the resume, and connect \
each one to something the job asks for.
- Keywords must be terms from the job description, and you must frame them as \
worth adding only if they truthfully describe the candidate's experience.
- Write in second person ("your resume"). Keep it plain and concrete.\
"""


def _bullets(items: list[str], limit: int = 25) -> str:
    """Render a list for the prompt, or a clear marker when it is empty."""
    trimmed = [i.strip() for i in items if i and i.strip()][:limit]
    return "\n".join(f"- {i}" for i in trimmed) if trimmed else "- (none)"


def _build_prompt(
    job: JobRequirements,
    resume: ResumeProfile,
    match: MatchResult,
    resume_text: str,
) -> str:
    """Assemble everything the model needs, with the analysis already decided."""

    years_required = (
        f"{job.required_experience_years:g} years"
        if job.required_experience_years is not None
        else "not stated in the job description"
    )
    years_candidate = (
        f"approximately {resume.experience_years:g} years"
        if resume.experience_years is not None
        else "not clearly determinable from the resume dates"
    )

    return f"""A resume has already been analysed against a job description. The \
scoring is complete and is not yours to change. Write the explanatory sections.

=== JOB ===
Title: {job.job_title or "not stated"}
Experience required: {years_required}

Required skills:
{_bullets(job.required_skills)}

Preferred skills:
{_bullets(job.preferred_skills)}

Responsibilities:
{_bullets(job.responsibilities)}

Emphasised keywords:
{_bullets(job.keywords)}

=== CANDIDATE ===
Experience: {years_candidate}

Roles held:
{_bullets(resume.roles)}

Skills and technologies listed:
{_bullets(list(resume.skills) + list(resume.technologies), limit=60)}

Projects:
{_bullets(resume.projects)}

Notable achievements:
{_bullets(resume.achievements)}

=== ANALYSIS ALREADY COMPUTED ===
Overall match: {match.score}/100 ({match.match_level})
Required skills matched: {match.breakdown.required_skills}%
Preferred skills matched: {match.breakdown.preferred_skills}%
Experience alignment: {match.breakdown.experience}%
Role alignment: {match.breakdown.role_alignment}%

Required skills FOUND in the resume:
{_bullets(match.matching_skills)}

Required skills NOT FOUND in the resume:
{_bullets(match.missing_skills)}

Preferred skills NOT FOUND in the resume:
{_bullets(match.missing_preferred_skills)}

=== RESUME TEXT (for exact wording) ===
{resume_text[: settings.max_resume_chars_to_model]}

=== YOUR TASK ===
Write, grounded strictly in the material above:

1. strengths — 3 to 5 items. Each names real evidence from the resume and ties \
it to a specific job requirement.

2. experience_alignment — 2 to 3 sentences comparing the candidate's experience \
to what the role asks for. State the numbers if both are known. If the resume \
does not make the total clear, say that plainly instead of estimating.

3. recommendations — 4 to 6 concrete resume edits. Focus on requirements that \
were not found, and on real experience that is present but under-described. \
Each must name the section to change and the change to make. Never suggest \
adding something the resume does not support.

4. keywords — 5 to 10 terms drawn from the job description that would be worth \
including if they truthfully describe the candidate's work.

5. summary — 2 to 4 sentences on overall alignment: where it is strong, where \
the gaps are. Describe fit only. Make no claim about hiring or interviews.

Consistency check: your narrative must agree with the computed analysis above. \
Do not describe a skill as present if it is listed as not found."""


async def generate_recommendations(
    job: JobRequirements,
    resume: ResumeProfile,
    match: MatchResult,
    resume_text: str,
) -> Recommendations:
    """Produce the strengths / alignment / recommendations / keywords / summary."""

    prompt = _build_prompt(job, resume, match, resume_text)
    return await generate_structured(
        prompt, RECOMMENDATION_SYSTEM_INSTRUCTION, Recommendations
    )
