# AI Resume Match Analyzer

Upload a resume, paste a job description, and get a transparent compatibility
score with specific, honest suggestions for improving the resume.

**ResumeMatch AI** — *See how well your resume matches the job.*

---

## Overview

Most "AI resume checkers" ask a language model for a percentage and print
whatever comes back. Run the same inputs twice and you get two different
numbers, with no way to explain either.

This project splits the problem in two:

- **Gemini extracts facts.** What skills does this job require? Which are
  merely preferred? What does the resume actually claim?
- **Python computes the score.** A weighted formula in
  [`matching_service.py`](backend/app/services/matching_service.py) turns those
  facts into a number.

The model never sees a score and never invents one. The same resume and job
description always produce the same result, and every point can be traced to a
specific rule.

## Demo

| | |
| --- | --- |
| **Live app** | **https://resumematch-ai-lyart.vercel.app** |
| **API** | https://resumematch-api-flax.vercel.app ([health](https://resumematch-api-flax.vercel.app/health) · [docs](https://resumematch-api-flax.vercel.app/docs)) |
| **Sample resume** | [`sample_data/sample_resume.pdf`](sample_data/sample_resume.pdf) |
| **Sample job description** | [`sample_data/sample_job_description.txt`](sample_data/sample_job_description.txt) |

Both are fictional. The pairing is deliberately imperfect — the resume covers
React, TypeScript, Python and PostgreSQL well but says nothing about Docker or
AWS — so you see a realistic mix of matches and gaps rather than a perfect score.

## Features

- **PDF resume upload** with drag-and-drop, 5 MB limit, and clear handling of
  scanned, encrypted and corrupted files
- **Deterministic match score** (0–100) computed in Python, not guessed by an LLM
- **Visible score breakdown** across four weighted categories, including which
  weights were actually applied
- **Matching and missing skills**, with required and nice-to-have separated
- **Experience alignment** that states what the resume does and doesn't establish
- **Specific resume improvements** — which section to change and what to add
- **Suggested keywords**, framed as useful only where they are truthful
- **AI summary** of overall alignment
- **Careful wording throughout**: a skill absent from a resume is reported as
  "not found in your resume", never as a claim about the candidate

## Tech Stack

| Layer | Choice | Why |
| --- | --- | --- |
| Frontend | Next.js 16 (App Router), TypeScript, Tailwind CSS v4 | One page, fully typed, no state library needed |
| Backend | FastAPI, Pydantic v2 | Pydantic models double as the API contract *and* the schema handed to Gemini |
| AI | Google Gemini (`gemini-3.5-flash`) via the `google-genai` SDK | Native structured output against a JSON schema |

> **Why `gemini-3.5-flash` and not the newer 3.7?** Benchmarked in August 2026,
> `gemini-3.7-flash` returned a 503 "high demand" on 3 of 3 structured
> extractions, `gemini-3.6-flash` succeeded 3/3 but averaged 14s per call, and
> `gemini-3.5-flash` succeeded 3/3 at ~4.6s. Since the whole request has to
> finish inside the host's 60-second function timeout, speed and reliability
> won. Change it with the `GEMINI_MODEL` environment variable — no code change
> needed.
| PDF | `pypdf` | Pure Python, no system dependencies |
| Tests | pytest | 105 tests, no API key required |
| Hosting | Vercel (frontend and backend) | Both deploy from this one repository |

Deliberately **not** used: LangChain, LlamaIndex, vector databases, RAG,
embeddings, agents, Redis, Celery, authentication, or a database. None of them
would earn their complexity here.

## Architecture

```
   Resume PDF                          Job Description
        |                                     |
        v                                     |
  PDF Extraction                              |
  (pypdf + cleanup)                           |
        |                                     |
        v                                     v
  Resume Extraction  <---- Gemini ---->  Job Requirement Extraction
  (ResumeProfile)         (2 calls,       (JobRequirements)
        |                 concurrent)            |
        +------------------+------------------+
                           |
                           v
                    Matching Engine
              (skill normalization + rules)
                           |
                           v
                 Deterministic Score 0-100
                  + four sub-scores
                           |
                           v
                    Gemini Analysis
              (1 call: strengths, gaps,
               recommendations, summary)
                           |
                           v
                  Structured JSON Response
                           |
                           v
                   Next.js Results UI
```

Each box is one module. Nothing reaches across.

## How It Works

### 1. PDF extraction — [`pdf_service.py`](backend/app/services/pdf_service.py)

Validates the upload (size, extension, `%PDF-` magic number), reads every page
with `pypdf`, then normalizes the result: rejoins words broken across line
breaks, unifies bullet glyphs, collapses the whitespace runs that multi-column
layouts leave behind.

If under 200 characters come out, the PDF is almost certainly scanned images.
V1 does no OCR, so it returns a message saying exactly that rather than sending
an empty string to the model.

### 2. Structured extraction — [`extraction_service.py`](backend/app/services/extraction_service.py)

Two Gemini calls, sent concurrently because they don't depend on each other.
Both are pure *extraction*: report what the document says, nothing more.

The job prompt spends most of its length on one distinction — **required vs
preferred** — because those carry very different weights downstream. "Must
have Kubernetes" and "Kubernetes a plus" are not the same requirement.

### 3. Structured LLM output

Each call passes a Pydantic model as `response_schema`. The Gemini API
constrains generation to that JSON Schema, so the response is valid JSON in the
expected shape. We then re-validate it ourselves — the API saying it will
comply is not the same as checking that it did.

If validation fails, `GeminiError` is raised and the user sees a plain message,
never a parse error.

### 4. Skill normalization — [`matching_service.py`](backend/app/services/matching_service.py)

Resumes and job descriptions rarely spell things the same way:

```
JS, ecmascript          -> javascript
TS                      -> typescript
React.js, ReactJS       -> react
Postgres, psql          -> postgresql
K8s                     -> kubernetes
RESTful APIs            -> rest api
```

The pipeline is: strip parentheticals and punctuation → check the alias table →
strip a plural "s" if it's safe → check the alias table again.

Order matters. Stripping plurals first would turn `react.js` into `react.j` and
`postgres` into `postgre`, and neither would ever reach its alias. A guard list
protects names that genuinely end in "s" (`kubernetes`, `aws`, `redis`,
`devops`).

This is a readable dictionary, not fuzzy matching or embeddings — on purpose.
Every match can be explained by pointing at a line.

### 5. Matching

A job skill counts as found if either:

1. its normalized form exactly matches a skill Gemini extracted from the
   resume, or
2. it appears as a whole word anywhere in the resume text.

Rule 2 is a safety net for technologies buried in a bullet that extraction
didn't surface as a top-level skill. Word boundaries stop "Go" from matching
inside "Google".

### 6. Weighted scoring

See [Match Score](#match-score) below.

### 7. AI recommendations — [`recommendation_service.py`](backend/app/services/recommendation_service.py)

The third Gemini call receives the finished score, the matched and missing skill
lists, and the resume text. Its job is to *explain* a decision Python already
made, which is what keeps the narrative from contradicting the number.

Its system prompt forbids: telling the candidate to claim anything the resume
doesn't support, predicting hiring outcomes, and asserting that the candidate
lacks a skill (the resume may simply not mention it).

If this call fails, the score and skill breakdown are still returned. The
narrative is a bonus, not a dependency.

---

## Match Score

**Gemini extracts and analyzes. Python calculates.**

### The formula

```
final = 0.50 x required_skills
      + 0.15 x preferred_skills
      + 0.20 x experience
      + 0.15 x role_alignment
```

Each component is 0–100.

#### Required skills — 50%

```
score = 100 x (required skills found in resume) / (required skills listed)
```

Duplicates are removed *after* normalization, so a job listing both "JS" and
"JavaScript" counts that skill once.

#### Preferred skills — 15%

Same calculation over the "nice to have" list. Weighted low on purpose: missing
every optional skill should not sink an otherwise strong match.

#### Experience — 20%

```
job states no requirement       -> category dropped (see below)
resume total not determinable   -> 50   (neutral; we can't verify either way)
candidate >= requirement        -> 100
candidate <  requirement        -> max(0, 100 - 20 x years_short)
```

Exceeding the requirement is capped at 100 rather than rewarded — being
over-qualified is not a better match, and paying out for it would make the
number harder to trust.

#### Role alignment — 15%

For each responsibility in the job description, count what fraction of its
meaningful words (3+ letters, stopwords removed) appear in the resume, then
average across responsibilities:

```
score = 100 x min(1, average_coverage / 0.60)
```

The `0.60` is a calibration constant: 60% word overlap counts as full credit.
Nobody's resume restates a job description verbatim, and without this the entire
category would score near zero for every candidate and stop discriminating
between them.

### Categories with no data are dropped

If a job description lists no "nice to have" skills, that is missing
information, not a zero. Scoring it as 0 would penalise the candidate for the
recruiter's brevity.

Instead the category is removed and the remaining weights are rescaled to sum
to 1. A job with no preferred skills and no stated years drops 0.35 of the
weight, so required skills becomes `0.50 / 0.65 = 77%` of the final score. The
API returns `weights_used` so the UI can show exactly what was applied.

### Match levels

| Score | Label |
| --- | --- |
| 90–100 | Excellent Match |
| 75–89 | Strong Match |
| 60–74 | Moderate Match |
| 40–59 | Partial Match |
| 0–39 | Low Match |

These describe fit only. They are not predictions about hiring.

---

## API

Base URL: your deployed backend, or `http://127.0.0.1:8000` locally.
Interactive docs at `/docs`.

### `GET /health`

```json
{ "status": "ok", "gemini_configured": true, "model": "gemini-3.5-flash" }
```

### `POST /analyze`

`multipart/form-data`:

| Field | Type | Notes |
| --- | --- | --- |
| `resume` | file | Text-based PDF, max 5 MB |
| `job_description` | string | 100–20,000 characters |

**200 response:**

```json
{
  "score": 63,
  "match_level": "Moderate Match",
  "score_breakdown": {
    "required_skills": 62,
    "preferred_skills": 0,
    "experience": 100,
    "role_alignment": 78
  },
  "weights_used": {
    "required_skills": 0.5,
    "preferred_skills": 0.15,
    "experience": 0.2,
    "role_alignment": 0.15
  },
  "matching_skills": ["React", "TypeScript", "Python", "REST APIs", "PostgreSQL"],
  "missing_skills": ["Docker", "AWS", "CI/CD"],
  "matched_preferred_skills": [],
  "missing_preferred_skills": ["Kubernetes", "GraphQL", "Terraform"],
  "strengths": ["..."],
  "experience_alignment": "...",
  "recommendations": ["..."],
  "keywords": ["..."],
  "summary": "...",
  "job_title": "Senior Full-Stack Engineer",
  "required_experience_years": 5,
  "candidate_experience_years": 6,
  "resume_roles": ["Senior Software Engineer"],
  "disclaimer": "Match scores are estimates..."
}
```

**Errors** always return `{"detail": "a sentence safe to show the user"}`:

| Status | When |
| --- | --- |
| 400 | Invalid, empty, oversized, encrypted, corrupted or scanned PDF |
| 422 | Job description too short or too long, or a field is missing |
| 502 | Gemini unavailable, rate-limited, or returned an unusable response |
| 500 | Anything unexpected (details are logged, never returned) |

---

## Project Structure

```
resume_builder/
├── backend/
│   ├── api/
│   │   └── index.py                    Vercel entrypoint (imports app.main:app)
│   ├── app/
│   │   ├── main.py                     FastAPI app, CORS, error handlers
│   │   ├── api/routes.py               GET /health, POST /analyze
│   │   ├── core/config.py              Environment-driven settings
│   │   ├── schemas/analysis.py         Every Pydantic model in the project
│   │   └── services/
│   │       ├── pdf_service.py          Validate + extract + normalize PDF text
│   │       ├── gemini_service.py       The ONLY module that calls Gemini
│   │       ├── extraction_service.py   Gemini calls 1 & 2 (extraction)
│   │       ├── matching_service.py     The scoring engine (no AI)
│   │       └── recommendation_service.py  Gemini call 3 (explanation)
│   ├── tests/                          105 tests, Gemini mocked
│   ├── requirements.txt
│   ├── vercel.json
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   │   ├── layout.tsx
│   │   │   ├── page.tsx                All page state lives here
│   │   │   └── globals.css             The colour palette as Tailwind tokens
│   │   ├── components/
│   │   │   ├── Header.tsx
│   │   │   ├── ResumeUpload.tsx        Drag-and-drop + file picker
│   │   │   ├── JobDescriptionInput.tsx
│   │   │   ├── StatusPanels.tsx        Loading and error states
│   │   │   ├── results/                The report cards
│   │   │   └── ui/                     Card, Badge, icons
│   │   └── lib/
│   │       ├── api.ts                  fetch wrapper + error translation
│   │       └── types.ts                TS mirror of the Pydantic models
│   └── .env.example
├── sample_data/
├── DEVELOPMENT.md                      Beginner-friendly architecture guide
└── README.md
```

## Local Development

Requires Node 18+ and Python 3.11+.

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

cp .env.example .env                 # add your GEMINI_API_KEY
uvicorn app.main:app --reload --port 8000
```

Get a free API key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey).

### Frontend

```bash
cd frontend
npm install
cp .env.example .env.local           # points at http://127.0.0.1:8000
npm run dev
```

Open http://localhost:3000.

### Tests and checks

```bash
cd backend  && pytest                # 105 tests, no API key needed
cd frontend && npx eslint .          # lint
cd frontend && npx tsc --noEmit      # type check
cd frontend && npm run build         # production build
```

## Environment Variables

### Backend (`backend/.env`)

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `GEMINI_API_KEY` | **Yes** | — | Google AI Studio key. Never committed. |
| `GEMINI_MODEL` | No | `gemini-3.5-flash` | Model used for all three calls |
| `ALLOWED_ORIGINS` | No | `*` | Comma-separated CORS origins |
| `MAX_UPLOAD_BYTES` | No | `5242880` | 5 MB upload limit |
| `MIN_RESUME_CHARS` | No | `200` | Below this, the PDF is treated as scanned |
| `MIN_JOB_DESCRIPTION_CHARS` | No | `100` | Minimum pasted job description |
| `MAX_JOB_DESCRIPTION_CHARS` | No | `20000` | Maximum pasted job description |

### Frontend (`frontend/.env.local`)

| Variable | Required | Purpose |
| --- | --- | --- |
| `NEXT_PUBLIC_API_URL` | **Yes** | Base URL of the FastAPI backend |

`NEXT_PUBLIC_` is a Next.js convention meaning the value is inlined into the
browser bundle. Only non-secrets belong behind it. The Gemini key lives on the
backend and never reaches the browser.

## Deployment

Two Vercel projects from this one repository.

### Backend

1. New Project → import this repo → **Root Directory: `backend`**
2. Vercel detects FastAPI and routes every path to `api/index.py`. The only job
   of `vercel.json` is to raise `maxDuration` to 60 seconds, since three Gemini
   calls do not fit in the 10-second default.
3. Environment variables: `GEMINI_API_KEY` (required) and optionally
   `GEMINI_MODEL`.
4. Deploy, then check `https://<backend>.vercel.app/health` — it should report
   `"gemini_configured": true`.

> **Gotcha worth knowing.** An earlier version of `vercel.json` added
> `"rewrites": [{"source": "/(.*)", "destination": "/api/index"}]`, which is the
> configuration most FastAPI-on-Vercel guides show. It rewrites the *path the
> function receives*, so FastAPI saw `/api/index` for every request and returned
> 404 for `/health`, `/analyze` and `/docs` alike — while still responding, which
> makes it look like a routing bug in your own app. Vercel's native FastAPI
> detection already routes everything to the app, so the rewrite must be removed,
> not fixed.

### Frontend

1. New Project → same repo → **Root Directory: `frontend`**
2. Environment variable: `NEXT_PUBLIC_API_URL` = the backend URL from above.
3. Deploy.

> `NEXT_PUBLIC_` variables are baked in at build time, so changing
> `NEXT_PUBLIC_API_URL` requires a redeploy, not just a restart.

If you would rather host the backend elsewhere, it is a standard FastAPI app —
`uvicorn app.main:app` runs anywhere (Render, Railway, Fly.io, a container).
Only `backend/api/index.py` and `backend/vercel.json` are Vercel-specific, and
neither is imported by the application code.

## Limitations

- **Text-based PDFs only.** Scanned or photographed resumes are detected and
  rejected with an explanation. No OCR in V1.
- **PDF only.** No DOCX support yet.
- **AI extraction is imperfect.** Gemini occasionally misses a skill in an
  unusually formatted resume, or reads a requirement as preferred when it was
  meant as required. Both shift the score.
- **This is not an ATS score.** No employer's applicant tracking system is
  being replicated or approximated. Every company configures theirs differently,
  and most weight things this tool cannot see.
- **Different employers want different things.** Two recruiters reading the same
  resume against the same posting will disagree. A single number cannot capture
  that.
- **Skill matching is lexical.** A resume describing "GitHub Actions pipelines"
  will not match a job asking for "CI/CD" unless one of them uses the other's
  words. That is a real limitation — and also exactly the kind of gap the
  recommendations are there to point out.
- **Years of experience are estimated** from employment dates. Gaps, overlapping
  roles and freelance work make this approximate, and the tool says "not clear
  from resume" rather than guessing when the dates don't support a total.

## Future Improvements

Not implemented, and not needed for V1:

- DOCX support
- Resume rewriting suggestions (draft the improved bullet, not just the advice)
- Side-by-side comparison against multiple job descriptions
- Downloadable PDF analysis report
- Analysis history
- Authentication and saved resumes

---

## Disclaimer

Match scores are estimates based on the information provided and do not
represent an employer's ATS or hiring decision. This tool will never suggest
adding a skill or experience that a resume does not support.
