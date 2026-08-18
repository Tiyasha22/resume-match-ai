"""
The matching engine. These are the most important tests in the project:
they pin down exactly how the score is produced.
"""

import pytest

from app.schemas.analysis import JobRequirements, ResumeProfile
from app.services.matching_service import (
    DEFAULT_WEIGHTS,
    build_resume_index,
    calculate_match,
    combine_scores,
    find_skill,
    match_level,
    normalize_skill,
    score_experience,
    score_role_alignment,
    score_skill_list,
)


# --- skill normalization ---------------------------------------------------


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("JS", "javascript"),
        ("js", "javascript"),
        ("TypeScript", "typescript"),
        ("TS", "typescript"),
        ("React.js", "react"),
        ("ReactJS", "react"),
        ("React", "react"),
        ("Postgres", "postgresql"),
        ("PostgreSQL", "postgresql"),
        ("Node.js", "nodejs"),
        ("Golang", "go"),
        ("K8s", "kubernetes"),
        ("Kubernetes (K8s)", "kubernetes"),
        ("GCP", "google cloud"),
        ("Amazon Web Services", "aws"),
        ("CI/CD", "ci/cd"),
        ("REST APIs", "rest api"),
        ("RESTful APIs", "rest api"),
        ("HTML5", "html"),
        ("Tailwind CSS", "tailwind"),
        ("ML", "machine learning"),
    ],
)
def test_normalize_maps_variants_to_one_form(raw, expected):
    assert normalize_skill(raw) == expected


@pytest.mark.parametrize("raw", ["C++", "C#", ".NET", "AWS", "Redis", "DevOps", "Kubernetes"])
def test_normalize_preserves_names_that_would_be_mangled(raw):
    """Punctuation and trailing-s names must survive intact."""
    assert normalize_skill(raw) == raw.lower()


def test_normalize_strips_real_plurals_only():
    assert normalize_skill("Microservices") == "microservice"
    assert normalize_skill("Analysis") == "analysis"  # not "analysi"


def test_normalize_handles_empty_input():
    assert normalize_skill("   ") == ""
    assert normalize_skill("!!!") == ""


# --- finding a skill in a resume -------------------------------------------


@pytest.fixture
def indexed_resume(resume_text):
    profile = ResumeProfile(
        skills=["JavaScript", "TypeScript", "React", "Python"],
        technologies=["FastAPI", "PostgreSQL", "Git"],
        experience_years=7,
        roles=["Senior Software Engineer", "Software Engineer"],
    )
    return build_resume_index(profile, resume_text)


def test_finds_skill_listed_in_resume(indexed_resume):
    lookup, blob = indexed_resume
    found, via = find_skill("React", lookup, blob)
    assert found and via == "React"


def test_finds_skill_through_an_alias(indexed_resume):
    """Job says 'JS', resume says 'JavaScript'."""
    lookup, blob = indexed_resume
    found, via = find_skill("JS", lookup, blob)
    assert found and via == "JavaScript"


def test_finds_skill_only_present_in_resume_body(indexed_resume):
    """'GitHub Actions' appears in a bullet but not in the skills list."""
    lookup, blob = indexed_resume
    found, via = find_skill("GitHub Actions", lookup, blob)
    assert found and via == "mentioned in resume text"


def test_missing_skill_is_not_found(indexed_resume):
    lookup, blob = indexed_resume
    found, via = find_skill("Kubernetes", lookup, blob)
    assert not found and via is None


def test_word_boundaries_prevent_false_positives(indexed_resume):
    """'Go' must not match inside 'GitHub' or 'Google'."""
    lookup, blob = indexed_resume
    found, _ = find_skill("Go", lookup, blob)
    assert not found


# --- skill list scoring ----------------------------------------------------


def test_skill_list_score_is_percentage_found(indexed_resume):
    lookup, blob = indexed_resume
    score, details = score_skill_list(
        ["React", "TypeScript", "Kubernetes", "Rust"], lookup, blob, "required"
    )
    assert score == 50  # 2 of 4
    assert [d.skill for d in details if d.found] == ["React", "TypeScript"]
    assert [d.skill for d in details if not d.found] == ["Kubernetes", "Rust"]


def test_skill_list_deduplicates_aliases(indexed_resume):
    """A job listing both 'JS' and 'JavaScript' must count that skill once."""
    lookup, blob = indexed_resume
    score, details = score_skill_list(["JS", "JavaScript"], lookup, blob, "required")
    assert len(details) == 1
    assert score == 100


def test_empty_skill_list_scores_none(indexed_resume):
    """No data is not the same as a zero score."""
    lookup, blob = indexed_resume
    score, details = score_skill_list([], lookup, blob, "preferred")
    assert score is None and details == []


# --- experience ------------------------------------------------------------


@pytest.mark.parametrize(
    "required,candidate,expected_score,expected_gap",
    [
        (5, 7, 100, 0.0),    # exceeds requirement, capped at 100
        (5, 5, 100, 0.0),    # exactly meets it
        (5, 4, 80, 1.0),     # 1 year short  -> -20
        (5, 3, 60, 2.0),     # 2 years short -> -40
        (5, 0, 0, 5.0),      # 5 years short -> floored at 0
        (5, None, 50, None), # resume unclear -> neutral
    ],
)
def test_experience_scoring(required, candidate, expected_score, expected_gap):
    score, gap = score_experience(required, candidate)
    assert score == expected_score
    assert gap == expected_gap


def test_experience_without_a_stated_requirement_scores_none():
    assert score_experience(None, 7) == (None, None)


# --- role alignment --------------------------------------------------------


def test_role_alignment_rewards_overlapping_responsibilities(resume_text):
    lookup, blob = build_resume_index(ResumeProfile(), resume_text)
    strong = score_role_alignment(
        ["Design and ship REST API endpoints", "Mentor junior engineers"], [], blob
    )
    weak = score_role_alignment(
        ["Operate Kubernetes clusters", "Manage Terraform infrastructure"], [], blob
    )
    assert strong > weak


def test_role_alignment_falls_back_to_keywords(resume_text):
    lookup, blob = build_resume_index(ResumeProfile(), resume_text)
    assert score_role_alignment([], ["dashboard", "mentoring"], blob) is not None


def test_role_alignment_with_no_data_scores_none(resume_text):
    lookup, blob = build_resume_index(ResumeProfile(), resume_text)
    assert score_role_alignment([], [], blob) is None


# --- combining -------------------------------------------------------------


def test_weights_sum_to_one():
    assert sum(DEFAULT_WEIGHTS.values()) == pytest.approx(1.0)


def test_combine_applies_default_weights():
    score, weights = combine_scores(
        {
            "required_skills": 100,
            "preferred_skills": 100,
            "experience": 100,
            "role_alignment": 100,
        }
    )
    assert score == 100
    assert weights == pytest.approx(DEFAULT_WEIGHTS)


def test_combine_is_a_weighted_average():
    # 80*.50 + 60*.15 + 100*.20 + 40*.15 = 40 + 9 + 20 + 6 = 75
    score, _ = combine_scores(
        {
            "required_skills": 80,
            "preferred_skills": 60,
            "experience": 100,
            "role_alignment": 40,
        }
    )
    assert score == 75


def test_missing_categories_are_dropped_and_weights_rescaled():
    """A job with no preferred skills and no stated years must not be
    penalised for it — the remaining weights are rescaled to sum to 1."""
    score, weights = combine_scores(
        {
            "required_skills": 80,
            "preferred_skills": None,
            "experience": None,
            "role_alignment": 40,
        }
    )
    assert set(weights) == {"required_skills", "role_alignment"}
    assert sum(weights.values()) == pytest.approx(1.0)
    # 0.50/0.65 = 0.7692, 0.15/0.65 = 0.2308 -> 80*.7692 + 40*.2308 = 70.8
    assert weights["required_skills"] == pytest.approx(0.7692, abs=1e-3)
    assert score == 71


def test_combine_with_no_data_at_all_returns_zero():
    assert combine_scores({"required_skills": None}) == (0, {})


# --- match levels ----------------------------------------------------------


@pytest.mark.parametrize(
    "score,label",
    [
        (100, "Excellent Match"), (90, "Excellent Match"),
        (89, "Strong Match"), (75, "Strong Match"),
        (74, "Moderate Match"), (60, "Moderate Match"),
        (59, "Partial Match"), (40, "Partial Match"),
        (39, "Low Match"), (0, "Low Match"),
    ],
)
def test_match_level_boundaries(score, label):
    assert match_level(score) == label


# --- end to end (still no AI) ----------------------------------------------


def test_calculate_match_end_to_end(resume_text):
    job = JobRequirements(
        job_title="Senior Full-Stack Engineer",
        required_skills=["React", "TypeScript", "Python", "REST APIs", "Kubernetes"],
        preferred_skills=["Docker", "PostgreSQL"],
        required_experience_years=5,
        responsibilities=["Design and ship REST API endpoints", "Mentor junior engineers"],
        keywords=["code review", "testing"],
    )
    resume = ResumeProfile(
        skills=["JavaScript", "TypeScript", "React", "Python"],
        technologies=["FastAPI", "PostgreSQL", "Git"],
        experience_years=7,
        roles=["Senior Software Engineer"],
    )

    result = calculate_match(job, resume, resume_text)

    assert 0 <= result.score <= 100
    assert result.match_level == match_level(result.score)

    # 4 of 5 required skills present -> 80
    assert result.breakdown.required_skills == 80
    assert "Kubernetes" in result.missing_skills
    assert "React" in result.matching_skills

    # 7 years vs 5 required -> full marks
    assert result.breakdown.experience == 100

    # PostgreSQL is listed, Docker is not
    assert result.matched_preferred_skills == ["PostgreSQL"]
    assert result.missing_preferred_skills == ["Docker"]

    assert result.experience_gap_years == 0.0
    assert sum(result.weights_used.values()) == pytest.approx(1.0)


def test_score_is_deterministic(resume_text):
    """The same inputs must always produce the same number."""
    job = JobRequirements(
        required_skills=["React", "Docker"],
        required_experience_years=3,
        responsibilities=["Build user interfaces"],
    )
    resume = ResumeProfile(skills=["React"], experience_years=7)
    scores = {calculate_match(job, resume, resume_text).score for _ in range(5)}
    assert len(scores) == 1


def test_completely_unrelated_resume_scores_low(resume_text):
    job = JobRequirements(
        required_skills=["Solidity", "Rust", "Kubernetes", "Terraform"],
        preferred_skills=["Go"],
        required_experience_years=10,
        responsibilities=["Operate blockchain validator infrastructure"],
    )
    resume = ResumeProfile(skills=["React"], experience_years=2)
    result = calculate_match(job, resume, resume_text)
    assert result.score < 40
    assert result.match_level == "Low Match"
