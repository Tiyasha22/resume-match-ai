"""
The matching engine — the heart of this project.

Gemini extracts *facts* (what skills does the job want? what skills does the
resume claim?). This file turns those facts into a *number*, using ordinary
Python that you can read, test, and argue with.

That split matters. If you ask an LLM "score this resume 0-100" you get a
different answer every time and no way to explain it. Here the model never
sees a score at all; it only reports what it found. Every point in the final
number can be traced back to a specific rule below.
"""

import re
from typing import Optional

from app.schemas.analysis import (
    JobRequirements,
    MatchResult,
    ResumeProfile,
    ScoreBreakdown,
    SkillMatch,
)

# ---------------------------------------------------------------------------
# Scoring weights
# ---------------------------------------------------------------------------
#
# Required skills dominate because that is what actually filters candidates.
# Preferred skills are worth real but limited credit — missing every "nice to
# have" should not sink an otherwise strong match. Experience and role
# alignment split the rest.
#
# These must sum to 1.0.

DEFAULT_WEIGHTS: dict[str, float] = {
    "required_skills": 0.50,
    "preferred_skills": 0.15,
    "experience": 0.20,
    "role_alignment": 0.15,
}

# Each full year of experience the candidate is short costs this many points.
# 20 means a candidate 2 years short scores 60 on experience, and someone 5+
# years short scores 0. Chosen so a small shortfall is survivable but a large
# one clearly is not.
EXPERIENCE_PENALTY_PER_YEAR = 20

# When the resume never states enough date information to total up years, we
# cannot claim a match and we should not claim a mismatch either. Neutral
# partial credit, surfaced honestly in the UI text.
EXPERIENCE_UNKNOWN_SCORE = 50

# For role alignment: what fraction of a responsibility's meaningful words
# must appear in the resume before we call that responsibility fully covered.
# Resumes never restate a job description word for word, so demanding 100%
# overlap would score every candidate near zero.
ROLE_FULL_CREDIT_COVERAGE = 0.60


# ---------------------------------------------------------------------------
# Skill normalization
# ---------------------------------------------------------------------------
#
# Job descriptions and resumes rarely spell a technology the same way. This
# maps common variants onto one canonical form so "JS" on a resume matches
# "JavaScript" in a job posting.
#
# Deliberately kept as a small, readable dictionary. A fuzzy-matching or
# embedding-based approach would catch more cases but would make the score
# much harder to explain — which is the whole point of this file.

SKILL_ALIASES: dict[str, str] = {
    # Languages
    "js": "javascript",
    "ecmascript": "javascript",
    "ts": "typescript",
    "py": "python",
    "python3": "python",
    "golang": "go",
    "c sharp": "c#",
    "csharp": "c#",
    "c plus plus": "c++",
    "cpp": "c++",
    # Frontend
    "react.js": "react",
    "reactjs": "react",
    "react js": "react",
    "next.js": "nextjs",
    "next js": "nextjs",
    "vue.js": "vue",
    "vuejs": "vue",
    "angular.js": "angular",
    "angularjs": "angular",
    "html5": "html",
    "css3": "css",
    "tailwind css": "tailwind",
    "tailwindcss": "tailwind",
    # Backend / runtime
    "node.js": "nodejs",
    "node js": "nodejs",
    "node": "nodejs",
    "express.js": "express",
    "expressjs": "express",
    "fast api": "fastapi",
    "dot net": ".net",
    "dotnet": ".net",
    "asp.net": ".net",
    # Data
    "postgres": "postgresql",
    "psql": "postgresql",
    "post gres sql": "postgresql",
    "mongo": "mongodb",
    "my sql": "mysql",
    "elastic search": "elasticsearch",
    "s3": "aws s3",
    # Cloud / infra
    "amazon web service": "aws",
    "amazon web services": "aws",
    "gcp": "google cloud",
    "google cloud platform": "google cloud",
    "microsoft azure": "azure",
    "k8s": "kubernetes",
    "ci cd": "ci/cd",
    "cicd": "ci/cd",
    "continuous integration": "ci/cd",
    "continuous integration continuous deployment": "ci/cd",
    "infrastructure as code": "iac",
    "github action": "github actions",
    # APIs
    "restful api": "rest api",
    "restful apis": "rest api",
    "rest apis": "rest api",
    "restful": "rest api",
    "rest": "rest api",
    "graph ql": "graphql",
    "grpc api": "grpc",
    # AI / ML
    "ml": "machine learning",
    "ai": "artificial intelligence",
    "nlp": "natural language processing",
    "llm": "large language models",
    "llms": "large language models",
    "large language model": "large language models",
    "tf": "tensorflow",
    # Practices
    "unit test": "unit testing",
    "test driven development": "tdd",
    "agile methodology": "agile",
    "agile methodologies": "agile",
    "scrum methodology": "agile",
    "version control": "git",
}


# Technology names that genuinely end in "s". Without this list the plural
# stripper below would turn "Kubernetes" into "kubernete" and "Redis" into
# "redi", and they would stop matching anything.
NO_PLURAL_STRIP = {
    "kubernetes", "aws", "redis", "devops", "jenkins", "rails", "ios",
    "cors", "https", "tls", "kafkas", "sass", "less", "pandas", "numpy",
    "nextjs", "nodejs", "reactjs", "vuejs", "expressjs", "angularjs",
}

# Reverse view of SKILL_ALIASES: canonical name -> the spellings that map onto
# it. Used when searching the raw resume text, so a job asking for "React"
# also looks for "React.js" and "ReactJS".
_ALIAS_VARIANTS: dict[str, set[str]] = {}
for _alias, _canonical in SKILL_ALIASES.items():
    _ALIAS_VARIANTS.setdefault(_canonical, set()).add(_alias)


def _clean_skill(raw: str) -> str:
    """Strip punctuation and casing, leaving the characters tech names need."""

    s = raw.strip().lower()

    # Drop parenthetical asides: "Kubernetes (K8s)" -> "kubernetes".
    s = re.sub(r"\([^)]*\)", " ", s)

    s = s.replace("&", " and ")

    # Keep the characters that carry meaning in tech names (+ # .) and turn
    # every other separator into a space. That preserves "c++", "c#" and
    # ".net", while "ci/cd" becomes "ci cd" and is restored by the alias table.
    s = re.sub(r"[^a-z0-9+#.\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()

    # Trailing sentence periods only. Leading dots matter (".net").
    return s.rstrip(".")


def _singularize(s: str) -> str:
    """Strip a trailing plural "s" when it is safe to do so.

    Guards, in order: too short, a known tech word, a word containing a dot
    ("react.js"), or an ending where the "s" is part of the word itself
    ("css", "status", "ios", "pandas", "analysis").
    """

    words = s.split()
    if not words:
        return s

    last = words[-1]
    if (
        len(last) > 3
        and last.endswith("s")
        and "." not in last
        and last not in NO_PLURAL_STRIP
        and not last.endswith(("ss", "us", "os", "as", "sis"))
    ):
        words[-1] = last[:-1]

    return " ".join(words)


def normalize_skill(raw: str) -> str:
    """Reduce a skill string to a canonical comparable form.

    "React.js " -> "react"        "JS" -> "javascript"
    "REST APIs" -> "rest api"     "Postgres" -> "postgresql"

    Order matters. The alias table is consulted on the cleaned string *first*,
    because entries like "react.js" and "postgres" would be mangled by the
    plural stripper ("react.j", "postgre") and never reach their alias.
    """

    cleaned = _clean_skill(raw)
    if not cleaned:
        return ""

    if cleaned in SKILL_ALIASES:
        return SKILL_ALIASES[cleaned]

    singular = _singularize(cleaned)
    return SKILL_ALIASES.get(singular, singular)


def _to_searchable_text(*parts: str) -> str:
    """Flatten free text into a normalized, whitespace-separated blob.

    Used for the "is this skill mentioned anywhere in the resume?" check.
    We keep + # . for the same reason normalize_skill does.
    """
    blob = " ".join(parts).lower()
    blob = re.sub(r"[^a-z0-9+#.\s]", " ", blob)
    return " " + re.sub(r"\s+", " ", blob).strip() + " "


def build_resume_index(profile: ResumeProfile, resume_text: str) -> tuple[dict[str, str], str]:
    """Prepare the two things we match a job skill against.

    Returns:
      1. A lookup of {normalized skill -> original wording}, built from the
         skills and technologies Gemini extracted.
      2. A searchable blob of the entire resume.

    Having both matters. Extraction sometimes misses a technology that is
    plainly written in a project bullet, so the raw text is a safety net.
    """

    lookup: dict[str, str] = {}
    for item in list(profile.skills) + list(profile.technologies):
        key = normalize_skill(item)
        if key and key not in lookup:
            lookup[key] = item.strip()

    searchable = _to_searchable_text(
        resume_text,
        " ".join(profile.skills),
        " ".join(profile.technologies),
        " ".join(profile.roles),
        " ".join(profile.projects),
        " ".join(profile.achievements),
    )

    return lookup, searchable


def _search_variants(job_skill: str, key: str) -> list[str]:
    """Every spelling worth looking for in the raw resume text.

    A job asking for "React" should also find "React.js" in a project bullet,
    so we search the canonical name plus the alias spellings that map onto it,
    plus the job's own wording.

    Two-character aliases like "js" and "ts" are excluded on purpose: a
    word-boundary search for "js" matches inside "Node.js", which would
    wrongly credit JavaScript to someone who only listed Node.
    """

    variants = {key, _clean_skill(job_skill)}
    variants |= {v for v in _ALIAS_VARIANTS.get(key, set()) if len(v) >= 3}
    return [v for v in variants if v]


def _mentioned_in_text(phrase: str, text_blob: str) -> bool:
    """Whole-phrase search with word boundaries.

    The boundaries stop "go" from matching inside "Google" and "r" from
    matching every stray letter. re.escape keeps "c++" and ".net" from being
    interpreted as regex syntax.
    """
    pattern = r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])"
    return re.search(pattern, text_blob) is not None


def find_skill(
    job_skill: str, resume_lookup: dict[str, str], resume_text_blob: str
) -> tuple[bool, Optional[str]]:
    """Decide whether one job skill is present in the resume.

    Two rules, checked in order:

      1. Exact match on the normalized form against a skill Gemini extracted
         from the resume. This is the strong signal — the candidate listed it.

      2. Whole-phrase match anywhere in the resume text, across all known
         spellings. Catches technologies buried in bullets that extraction
         did not surface as a top-level skill.

    Returns (found, the wording that matched).
    """

    key = normalize_skill(job_skill)
    if not key:
        return False, None

    if key in resume_lookup:
        return True, resume_lookup[key]

    for variant in _search_variants(job_skill, key):
        if _mentioned_in_text(variant, resume_text_blob):
            return True, "mentioned in resume text"

    return False, None


# ---------------------------------------------------------------------------
# The four sub-scores
# ---------------------------------------------------------------------------


def score_skill_list(
    job_skills: list[str],
    resume_lookup: dict[str, str],
    resume_text_blob: str,
    importance: str,
) -> tuple[Optional[int], list[SkillMatch]]:
    """Score one list of skills as the percentage found in the resume.

    Returns (score, per-skill detail). Score is None when the job listed no
    skills of this kind — that is "no data", not "zero match", and the caller
    handles it by removing this category's weight entirely.
    """

    # De-duplicate on the normalized form so a job that says both "JS" and
    # "JavaScript" doesn't count that skill twice.
    seen: set[str] = set()
    details: list[SkillMatch] = []

    for skill in job_skills:
        key = normalize_skill(skill)
        if not key or key in seen:
            continue
        seen.add(key)

        found, via = find_skill(skill, resume_lookup, resume_text_blob)
        details.append(
            SkillMatch(
                skill=skill.strip(),
                found=found,
                matched_via=via,
                importance=importance,  # type: ignore[arg-type]
            )
        )

    if not details:
        return None, []

    hits = sum(1 for d in details if d.found)
    return round(100 * hits / len(details)), details


def score_experience(
    required_years: Optional[float], candidate_years: Optional[float]
) -> tuple[Optional[int], Optional[float]]:
    """Compare years of experience.

    Returns (score, gap in years). Rules:

      - Job states no requirement            -> None (category dropped)
      - Resume total can't be determined     -> neutral 50, no gap claimed
      - Candidate meets or exceeds the bar    -> 100
      - Candidate is short                    -> 100 - 20 per missing year

    Exceeding the requirement is capped at 100 rather than rewarded. Being
    over-qualified is not a better match, and inflating the score for it would
    make the number harder to trust.
    """

    if required_years is None:
        return None, None

    if candidate_years is None:
        return EXPERIENCE_UNKNOWN_SCORE, None

    if candidate_years >= required_years:
        return 100, 0.0

    gap = required_years - candidate_years
    score = max(0, round(100 - gap * EXPERIENCE_PENALTY_PER_YEAR))
    return score, round(gap, 1)


# Words that appear in nearly every responsibility bullet and therefore carry
# no signal about whether the resume actually covers that responsibility.
_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "our", "you",
    "your", "will", "are", "have", "has", "was", "were", "been", "being", "all",
    "any", "can", "may", "who", "how", "what", "when", "where", "them", "they",
    "their", "its", "his", "her", "not", "but", "out", "use", "used", "using",
    "other", "across", "within", "about", "over", "under", "such", "than",
    "then", "also", "well", "work", "working", "team", "teams", "role", "roles",
    "new", "high", "strong", "ability", "able", "help", "helping", "ensure",
    "ensuring", "including", "include", "includes", "various", "etc",
}


def _content_words(phrase: str) -> list[str]:
    """The meaningful words in a phrase: 3+ letters, not a stopword."""
    words = re.findall(r"[a-z0-9+#.]{3,}", phrase.lower())
    return [w for w in words if w not in _STOPWORDS]


def score_role_alignment(
    responsibilities: list[str], job_keywords: list[str], resume_text_blob: str
) -> Optional[int]:
    """Measure how much of the job's day-to-day work the resume speaks to.

    For each responsibility we compute what fraction of its meaningful words
    appear somewhere in the resume, then treat ROLE_FULL_CREDIT_COVERAGE
    (60%) overlap as a complete match and average across responsibilities.

    Why the 60% calibration: nobody's resume restates a job description
    verbatim. A candidate who genuinely does the work will echo most of the
    key nouns ("API", "design", "review", "deploy") but never all of them.
    Without this the entire category would score near zero for everyone and
    stop discriminating between candidates.

    Falls back to the job's keyword list if no responsibilities were extracted,
    and returns None if there is nothing to compare against at all.
    """

    phrases = [r for r in responsibilities if r.strip()]
    if not phrases:
        phrases = [k for k in job_keywords if k.strip()]
    if not phrases:
        return None

    coverages: list[float] = []
    for phrase in phrases:
        words = _content_words(phrase)
        if not words:
            continue
        hits = sum(1 for w in set(words) if _mentioned_in_text(w, resume_text_blob))
        coverages.append(hits / len(set(words)))

    if not coverages:
        return None

    average_coverage = sum(coverages) / len(coverages)
    scaled = average_coverage / ROLE_FULL_CREDIT_COVERAGE
    return max(0, min(100, round(scaled * 100)))


# ---------------------------------------------------------------------------
# Putting it together
# ---------------------------------------------------------------------------


def match_level(score: int) -> str:
    """Human label for a score. Deliberately describes fit, never outcome."""
    if score >= 90:
        return "Excellent Match"
    if score >= 75:
        return "Strong Match"
    if score >= 60:
        return "Moderate Match"
    if score >= 40:
        return "Partial Match"
    return "Low Match"


def combine_scores(sub_scores: dict[str, Optional[int]]) -> tuple[int, dict[str, float]]:
    """Weighted average of the categories that actually had data.

    A category scoring None means the job description never gave us anything
    to measure — for instance it listed no "nice to have" skills. Scoring that
    as 0 would punish the candidate for the recruiter's brevity, so instead we
    drop the category and rescale the remaining weights to sum to 1.

    Example: a job with no preferred skills and no stated years drops 0.35 of
    the weight, so required_skills becomes 0.50/0.65 = 77% of the final score.

    Returns (final score 0-100, the weights actually used).
    """

    active = {k: v for k, v in sub_scores.items() if v is not None}
    if not active:
        return 0, {}

    total_weight = sum(DEFAULT_WEIGHTS[k] for k in active)
    weights_used = {
        k: round(DEFAULT_WEIGHTS[k] / total_weight, 4) for k in active
    }

    final = sum(active[k] * weights_used[k] for k in active)
    return max(0, min(100, round(final))), weights_used


def calculate_match(
    job: JobRequirements, resume: ResumeProfile, resume_text: str
) -> MatchResult:
    """Run the whole deterministic pipeline. No network calls, no AI."""

    resume_lookup, resume_blob = build_resume_index(resume, resume_text)

    required_score, required_details = score_skill_list(
        job.required_skills, resume_lookup, resume_blob, "required"
    )
    preferred_score, preferred_details = score_skill_list(
        job.preferred_skills, resume_lookup, resume_blob, "preferred"
    )
    experience_score, experience_gap = score_experience(
        job.required_experience_years, resume.experience_years
    )
    role_score = score_role_alignment(job.responsibilities, job.keywords, resume_blob)

    final_score, weights_used = combine_scores(
        {
            "required_skills": required_score,
            "preferred_skills": preferred_score,
            "experience": experience_score,
            "role_alignment": role_score,
        }
    )

    all_details = required_details + preferred_details

    return MatchResult(
        score=final_score,
        match_level=match_level(final_score),
        # A dropped category is reported as 0 in the breakdown but carries no
        # weight; `weights_used` is what tells the UI it wasn't counted.
        breakdown=ScoreBreakdown(
            required_skills=required_score or 0,
            preferred_skills=preferred_score or 0,
            experience=experience_score or 0,
            role_alignment=role_score or 0,
        ),
        weights_used=weights_used,
        matching_skills=[d.skill for d in required_details if d.found],
        missing_skills=[d.skill for d in required_details if not d.found],
        matched_preferred_skills=[d.skill for d in preferred_details if d.found],
        missing_preferred_skills=[d.skill for d in preferred_details if not d.found],
        skill_details=all_details,
        experience_gap_years=experience_gap,
    )
