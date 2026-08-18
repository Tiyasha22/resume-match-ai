"""
Gemini calls #1 and #2: turn raw text into structured data.

These are pure *extraction* prompts. The model is asked to report what is
written in the document — nothing more. It never scores, ranks, compares or
speculates. Keeping extraction and judgement apart is what makes the final
score reproducible and explainable.
"""

from app.core.config import settings
from app.schemas.analysis import JobRequirements, ResumeProfile
from app.services.gemini_service import generate_structured

# ---------------------------------------------------------------------------
# Call #1 — resume
# ---------------------------------------------------------------------------

RESUME_SYSTEM_INSTRUCTION = """\
You extract structured data from resumes. You are a careful reader, not an \
interpreter.

Absolute rules:
- Report only what the resume actually states. Never infer a skill from a job \
title, an employer's industry, or a related technology.
- If the resume says "React", do not also record "Redux", "JSX" or "frontend \
frameworks" unless those words appear.
- Never invent employers, dates, degrees or projects.
- For experience_years, add up professional employment dates only. Exclude \
internships, coursework and personal projects. If dates are missing, partial, \
or too ambiguous to total confidently, return null rather than guessing.
- Use the resume's own wording for skill names, but keep them short (the tool \
name, not a sentence).
- If a section is absent from the resume, return an empty list for it.\
"""


async def extract_resume_profile(resume_text: str) -> ResumeProfile:
    """Read a resume's text and return a ResumeProfile."""

    # Truncation keeps token cost and latency bounded. Resumes are front-loaded
    # with the most relevant information, so cutting the tail is low-risk.
    text = resume_text[: settings.max_resume_chars_to_model]

    prompt = f"""Extract structured information from the resume below.

Only record information that is explicitly present in the text.

--- RESUME START ---
{text}
--- RESUME END ---"""

    return await generate_structured(prompt, RESUME_SYSTEM_INSTRUCTION, ResumeProfile)


# ---------------------------------------------------------------------------
# Call #2 — job description
# ---------------------------------------------------------------------------

JOB_SYSTEM_INSTRUCTION = """\
You extract structured requirements from job descriptions.

The single most important thing you do is separate mandatory requirements from \
optional ones, because they are weighted very differently downstream.

Treat as REQUIRED when the text uses: "required", "must have", "you have", \
"we need", "essential", or lists the skill in a plain requirements section \
with no softening language.

Treat as PREFERRED when the text uses: "nice to have", "preferred", "bonus", \
"a plus", "ideally", "desirable", "familiarity with", "exposure to", or places \
the skill under a "Nice to have" / "Bonus points" heading.

Further rules:
- A skill belongs in exactly one of the two lists. Never repeat it.
- Skill names must be short and concrete: "PostgreSQL", not "experience with \
relational databases such as PostgreSQL".
- required_experience_years: the minimum stated. For "3-5 years" return 3. For \
"5+ years" return 5. If no number is given, return null. Do not estimate a \
number from the seniority of the title.
- responsibilities: short phrases describing the actual day-to-day work.
- keywords: important domain terms the posting emphasises that are not already \
captured as skills (e.g. "microservices", "accessibility", "agile").\
"""


async def extract_job_requirements(job_description: str) -> JobRequirements:
    """Read a job description and return a JobRequirements object."""

    prompt = f"""Extract the structured requirements from the job description below.

Pay close attention to whether each skill is mandatory or optional.

--- JOB DESCRIPTION START ---
{job_description.strip()}
--- JOB DESCRIPTION END ---"""

    return await generate_structured(prompt, JOB_SYSTEM_INSTRUCTION, JobRequirements)
