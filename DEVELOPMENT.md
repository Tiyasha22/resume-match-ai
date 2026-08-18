# Development Guide

This document explains **how the project works**, not how to install it (that's
in the [README](README.md)). It assumes you can read TypeScript and Python but
have not built a full-stack AI app before.

Read it top to bottom and you'll be able to explain every step from clicking
"Analyze Match" to seeing a score.

---

## Table of contents

1. [The big picture](#1-the-big-picture)
2. [How Next.js talks to FastAPI](#2-how-nextjs-talks-to-fastapi)
3. [Multipart file uploads](#3-multipart-file-uploads)
4. [How FastAPI receives the PDF](#4-how-fastapi-receives-the-pdf)
5. [How Python extracts PDF text](#5-how-python-extracts-pdf-text)
6. [What Pydantic does](#6-what-pydantic-does)
7. [What structured output means](#7-what-structured-output-means)
8. [How Gemini is called](#8-how-gemini-is-called)
9. [How resume and job data are compared](#9-how-resume-and-job-data-are-compared)
10. [How the scoring algorithm works](#10-how-the-scoring-algorithm-works)
11. [How recommendations are generated](#11-how-recommendations-are-generated)
12. [How the frontend renders the result](#12-how-the-frontend-renders-the-result)
13. [What each file does](#13-what-each-file-does)
14. [How the tests work](#14-how-the-tests-work)
15. [Design decisions worth defending](#15-design-decisions-worth-defending)

---

## 1. The big picture

Two separate programs run at the same time:

| | Frontend | Backend |
| --- | --- | --- |
| Language | TypeScript | Python |
| Framework | Next.js | FastAPI |
| Port (dev) | 3000 | 8000 |
| Job | Collect input, render results | Parse PDF, call Gemini, compute the score |

They share nothing but JSON over HTTP. You could delete the frontend and drive
the backend with `curl`; you could rewrite the frontend in Vue and change
nothing in Python. That's the point of the split.

The **one rule** that shapes the whole backend:

> Gemini extracts facts. Python makes decisions.

Every design choice downstream follows from it.

---

## 2. How Next.js talks to FastAPI

### They are different origins

In development the browser loads the page from `localhost:3000` but needs to
send data to `localhost:8000`. Different port = different **origin**, and
browsers block cross-origin requests by default.

The backend opts in, in [`main.py`](backend/app/main.py):

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
)
```

This is **CORS** — Cross-Origin Resource Sharing. The browser first sends an
`OPTIONS` "preflight" request asking "may I POST here?", and only sends the real
request if the server's headers say yes.

`allow_credentials=False` is deliberate: there are no cookies and no login, so
the API never needs to trust the browser's identity.

### Where the URL comes from

[`src/lib/api.ts`](frontend/src/lib/api.ts):

```ts
const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000")
  .replace(/\/$/, "");
```

`NEXT_PUBLIC_` is a Next.js convention. Variables with that prefix are
**inlined into the JavaScript bundle at build time** so browser code can read
them. Anything without the prefix stays server-side.

Two consequences worth understanding:

1. **Never put a secret behind `NEXT_PUBLIC_`.** It ships to every visitor. The
   Gemini key lives only on the backend.
2. **Changing it requires a rebuild**, not just a restart, because the value was
   baked into the bundle.

### Why is `api.ts` a separate file?

Every component could call `fetch` directly. Centralising it means the
translation from *"the network did something bad"* to *"here is a sentence for
the user"* is written once. `page.tsx` only ever handles `ApiError`.

---

## 3. Multipart file uploads

To send a resume PDF **and** a job description in one request, you need a format
that can carry binary and text together. That format is
`multipart/form-data`.

```ts
const formData = new FormData();
formData.append("resume", resume);              // a File object
formData.append("job_description", jobDescription);

await fetch(`${API_URL}/analyze`, { method: "POST", body: formData });
```

On the wire it looks roughly like this:

```
Content-Type: multipart/form-data; boundary=----Boundary7MA4YWxk

------Boundary7MA4YWxk
Content-Disposition: form-data; name="resume"; filename="resume.pdf"
Content-Type: application/pdf

%PDF-1.4 ...raw bytes...
------Boundary7MA4YWxk
Content-Disposition: form-data; name="job_description"

We are hiring a Senior Full-Stack Engineer...
------Boundary7MA4YWxk--
```

The `boundary` is a random string that can't appear in the data, used to
separate the parts.

> **The one gotcha:** never set `Content-Type` yourself when sending
> `FormData`. The browser must set it, because only the browser knows the
> boundary string it generated. Setting it by hand produces a header without a
> boundary and the server can't parse the body.

Why not base64 the PDF into JSON instead? It would work, but base64 inflates the
payload by ~33% and both sides have to encode and decode it. Multipart is what
the platform already does.

---

## 4. How FastAPI receives the PDF

[`routes.py`](backend/app/api/routes.py):

```python
@router.post("/analyze", response_model=AnalysisResponse)
async def analyze(
    resume: UploadFile = File(...),
    job_description: str = Form(...),
) -> AnalysisResponse:
```

FastAPI reads the type hints and does the rest:

- `File(...)` → "this field is an uploaded file"; you get an `UploadFile`
  wrapping a spooled temporary file
- `Form(...)` → "this field is a text form field"
- `...` (Ellipsis) is Pydantic's marker for **required**
- `response_model=AnalysisResponse` makes FastAPI validate what you return and
  generate the OpenAPI docs at `/docs`

Parsing the multipart body is handled by `python-multipart`, which is why it's
in `requirements.txt` even though no code imports it.

`await resume.read()` gives you the bytes. It's `await`ed because reading from
disk is I/O — while it happens, the server can serve other requests.

### The route stays thin on purpose

Look at what `analyze` actually does: validate inputs, call five services in
order, assemble a response. Every real decision lives in `app/services/`. That
means you can unit-test the scoring engine without an HTTP request, and read
the route as a summary of the whole pipeline.

---

## 5. How Python extracts PDF text

[`pdf_service.py`](backend/app/services/pdf_service.py). Three stages.

### Validate first, cheaply

```python
if not content.startswith(b"%PDF-"):
    raise PdfError("That file doesn't look like a valid PDF...")
```

Every PDF begins with the bytes `%PDF-`. This "magic number" check catches a
`.docx` someone renamed to `.pdf` — an extension is just part of a filename and
proves nothing.

### Extract

```python
reader = PdfReader(io.BytesIO(content))
pages = [page.extract_text() or "" for page in reader.pages]
```

`io.BytesIO` wraps the bytes we already have in memory so they look like a file
object. Nothing is written to disk — which is also why the app can honestly say
it doesn't store your resume.

A PDF stores *glyphs at coordinates*, not sentences. `extract_text()` reverses
that as best it can, which is why the output needs cleaning.

### Normalize

```python
text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)   # "experi-\nence" -> "experience"
text = re.sub(r"[•●▪‣⁃·]", "•", text)          # one bullet character
text = re.sub(r"[ \t]+", " ", text)            # collapse layout spacing
```

Two-column resumes are the worst offenders — they produce long runs of spaces
used purely for visual positioning. Cleaning this up measurably improves what
Gemini extracts.

### Detect scanned PDFs

```python
if len(text) < settings.min_resume_chars:   # 200
    raise PdfError("We couldn't extract text from this PDF...")
```

If a resume is a photo or a scan, the pages contain images, not text, and
`extract_text()` returns almost nothing. Rather than send an empty string to
Gemini and get a confident analysis of nothing, we stop and explain.

**Why `PdfError` is its own exception class:** its message is written to be
shown to a user. The route can therefore do
`raise HTTPException(400, detail=str(exc))` and know nothing internal leaks.

---

## 6. What Pydantic does

Pydantic turns a class into a runtime-validated data shape.

```python
class ScoreBreakdown(BaseModel):
    required_skills: int
    preferred_skills: int
    experience: int
    role_alignment: int
```

Construct it with a string where an `int` belongs and it raises immediately,
rather than failing three functions later.

In this project the same models do **four** jobs:

| Job | How |
| --- | --- |
| Validate incoming requests | FastAPI reads the type hints |
| Define the API response | `response_model=AnalysisResponse` |
| **Tell Gemini what JSON to produce** | `response_schema=ResumeProfile` |
| **Validate what Gemini sent back** | `schema.model_validate_json(raw)` |

The last two are the interesting ones, and the reason
[`schemas/analysis.py`](backend/app/schemas/analysis.py) is worth reading
closely.

### `Field(description=...)` is a prompt

```python
required_experience_years: Optional[float] = Field(
    default=None,
    description=(
        "Minimum years of professional experience stated. For a range like "
        "'3-5 years' use the lower bound. Null if not stated."
    ),
)
```

That description is emitted into the JSON Schema that Gemini receives, so the
model reads it as an instruction about that specific field. Field descriptions
are part of your prompt engineering — not documentation for humans.

---

## 7. What structured output means

### The problem

Ask a model for JSON in plain English and you eventually get:

````text
Sure! Here's the JSON you asked for:

```json
{"skills": ["React", "Python"]}
```

Let me know if you'd like me to adjust anything!
````

Now you're writing regexes to find the JSON, and one day the model uses single
quotes or adds a trailing comma and your parser breaks.

### The fix

Modern APIs accept a **JSON Schema** and constrain generation to it:

```python
config = types.GenerateContentConfig(
    system_instruction=system_instruction,
    response_mime_type="application/json",
    response_schema=schema,          # a Pydantic model class
)
```

The `google-genai` SDK converts the Pydantic model to JSON Schema, passes it to
the API, and hands back `response.parsed` — an already-constructed instance of
your model.

### We still validate

```python
parsed = getattr(response, "parsed", None)
if isinstance(parsed, schema):
    return parsed

raw = getattr(response, "text", None)
if not raw:
    raise GeminiError("The AI service returned an empty response...")
return schema.model_validate_json(raw)     # raises if the shape is wrong
```

Two reasons. First, `.parsed` can be empty even when valid JSON came back, so
the raw-text path is a real fallback. Second, trusting a remote service's
promise about its own output is not the same as checking it — and if the check
fails, the user gets a sentence rather than a stack trace.

---

## 8. How Gemini is called

Everything AI-related goes through one function in
[`gemini_service.py`](backend/app/services/gemini_service.py):

```python
async def generate_structured(prompt, system_instruction, schema) -> T:
    return await asyncio.to_thread(_generate_sync, prompt, system_instruction, schema)
```

No other module imports the Google SDK. Swapping providers means editing this
one file.

### Why `asyncio.to_thread`

The SDK call is **blocking**: it sends a request and the thread waits. In an
async server, blocking the event loop stops the server serving anyone else.
`to_thread` moves the wait onto a worker thread so the loop stays free.

That's what makes this possible in `routes.py`:

```python
resume_profile, job_requirements = await asyncio.gather(
    extract_resume_profile(resume_text),
    extract_job_requirements(job_text),
)
```

The two extractions don't depend on each other, so they run **at the same
time**. Sequentially the user waits `resume + job + recommendations`; this way
they wait `max(resume, job) + recommendations` — roughly a third less.

### Lazy client creation

```python
_client = None

def get_client():
    global _client
    if not settings.gemini_configured:
        raise GeminiError("The AI service is not configured on the server...")
    if _client is None:
        from google import genai
        _client = genai.Client(api_key=settings.gemini_api_key)
    return _client
```

Created on first use, then cached. Two payoffs: the test suite can import the
whole app without an API key, and a serverless cold start doesn't build a client
it may never use.

### Errors become sentences

```python
def _classify_error(exc):
    text = str(exc).lower()
    if "429" in text or "quota" in text:
        return "The AI service is busy right now (rate limit reached)..."
    if "403" in text or "api key" in text:
        return "The AI service rejected the server's credentials..."
    ...
```

A user should never see `google.genai.errors.ClientError: 429
RESOURCE_EXHAUSTED`. This function is the translation layer, and it's directly
unit-tested.

### The three calls

| # | File | Purpose | Schema |
| --- | --- | --- | --- |
| 1 | `extraction_service.py` | Read the resume | `ResumeProfile` |
| 2 | `extraction_service.py` | Read the job description | `JobRequirements` |
| 3 | `recommendation_service.py` | Explain the result | `Recommendations` |

Calls 1 and 2 are concurrent. Call 3 must wait, because it is given the finished
score.

### Prompt design: extraction vs analysis

The extraction prompts are relentlessly narrow:

```text
- Report only what the resume actually states. Never infer a skill from a job
  title, an employer's industry, or a related technology.
- If the resume says "React", do not also record "Redux", "JSX" or "frontend
  frameworks" unless those words appear.
```

Without that, models helpfully "complete" a profile — a candidate who lists
React acquires Redux, someone at a bank acquires "financial services domain
knowledge". That invented data would flow straight into the score.

The job prompt spends most of its length on one distinction:

```text
Treat as REQUIRED when the text uses: "required", "must have", "you have"...
Treat as PREFERRED when the text uses: "nice to have", "preferred", "bonus"...
```

Because required skills are worth 50% of the score and preferred only 15%,
getting this boundary wrong is the single largest source of scoring error.

---

## 9. How resume and job data are compared

[`matching_service.py`](backend/app/services/matching_service.py) — the file to
read most carefully.

### The problem

The job says `JS`. The resume says `JavaScript`. A naive `==` says no match.

### Normalization

```python
def normalize_skill(raw: str) -> str:
    cleaned = _clean_skill(raw)                    # punctuation, casing, parens
    if cleaned in SKILL_ALIASES:                   # alias table FIRST
        return SKILL_ALIASES[cleaned]
    singular = _singularize(cleaned)               # then plurals
    return SKILL_ALIASES.get(singular, singular)   # alias table again
```

**The ordering is the whole trick, and getting it wrong is a real bug.** If you
singularize first:

- `react.js` → `react.j` (the plural stripper eats the "s" in ".js")
- `postgres` → `postgre`

Neither ever reaches its alias entry. Checking the table first catches them
intact.

A guard list protects names that genuinely end in "s":

```python
NO_PLURAL_STRIP = {"kubernetes", "aws", "redis", "devops", "jenkins", ...}
```

Without it, `Kubernetes` becomes `kubernete` and matches nothing.

### Matching

```python
if key in resume_lookup:                    # rule 1: extracted skill list
    return True, resume_lookup[key]

for variant in _search_variants(job_skill, key):
    if _mentioned_in_text(variant, resume_text_blob):   # rule 2: raw text
        return True, "mentioned in resume text"
```

Rule 1 is the strong signal — the candidate listed it. Rule 2 is the safety net
for a technology mentioned in a project bullet that extraction didn't surface.

`_search_variants` uses a **reverse alias map**: a job asking for `React` also
searches for `react.js`, `reactjs`, `react js`. Aliases shorter than three
characters are excluded, because a word-boundary search for `js` matches inside
`node.js` and would wrongly credit JavaScript to someone who only listed Node.

Word boundaries matter:

```python
pattern = r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])"
```

Without them, `Go` matches inside `Google`, `R` matches everywhere, and every
resume scores 100%. `re.escape` keeps `c++` and `.net` from being read as regex
syntax.

### Why not embeddings?

Semantic similarity would catch "GitHub Actions" ≈ "CI/CD", which this misses.
It would also make the score unexplainable — you could no longer point at a line
and say *this is why*. For a tool whose main promise is transparency, that's the
wrong trade. It's listed as a known limitation instead.

---

## 10. How the scoring algorithm works

Four sub-scores, each 0–100, combined by weight.

### Required skills — 50%

```python
hits = sum(1 for d in details if d.found)
return round(100 * hits / len(details))
```

De-duplication happens **after** normalization, so a job listing both "JS" and
"JavaScript" counts that skill once.

### Preferred skills — 15%

Identical calculation, much lower weight. Missing every "nice to have" shouldn't
sink an otherwise strong candidate.

### Experience — 20%

```python
if required_years is None:      return None, None                  # no data
if candidate_years is None:     return 50, None                    # unverifiable
if candidate_years >= required_years:  return 100, 0.0
gap = required_years - candidate_years
return max(0, round(100 - gap * 20)), round(gap, 1)
```

Two decisions worth explaining out loud:

- **Exceeding the requirement is capped at 100.** Over-qualified is not a better
  match. Rewarding it would make the number harder to trust.
- **Unknown scores 50, not 0.** If the resume's dates don't support a total, we
  can't claim a match — but we mustn't claim a mismatch either. The UI surfaces
  this honestly as "Not clear from resume".

### Role alignment — 15%

```python
coverage = matched_content_words / total_content_words   # per responsibility
scaled   = average_coverage / ROLE_FULL_CREDIT_COVERAGE  # 0.60
return max(0, min(100, round(scaled * 100)))
```

For each responsibility, how much of its vocabulary appears in the resume?
Stopwords (`the`, `and`, `team`, `ensure`, ...) are stripped first, since they
appear in every posting and carry no signal.

**Why 0.60?** Nobody's resume restates a job description word for word. Someone
who genuinely does the work echoes most of the key nouns — "API", "design",
"review", "deploy" — but never all of them. Demanding 100% overlap would score
every candidate near zero and stop discriminating between them. 60% overlap
earning full credit is a calibration constant, and it's a named constant with a
comment precisely so it can be argued with.

### Combining, and dropping empty categories

```python
active = {k: v for k, v in sub_scores.items() if v is not None}
total_weight = sum(DEFAULT_WEIGHTS[k] for k in active)
weights_used = {k: DEFAULT_WEIGHTS[k] / total_weight for k in active}
final = sum(active[k] * weights_used[k] for k in active)
```

A category scoring `None` means the job description gave us nothing to measure.
Scoring that as 0 would penalise the candidate for the recruiter's brevity — a
posting that lists no "nice to have" skills would cost every applicant 15
points.

So the category is dropped and the rest are rescaled to sum to 1. With no
preferred skills and no stated years, required skills becomes
`0.50 / 0.65 = 77%` of the score.

`weights_used` is returned to the frontend, which shows "50% of the final score"
under each bar — or explains that the category wasn't scored.

### Why not just ask Gemini for a number?

Three reasons, and this is the question an interviewer will ask:

1. **Determinism.** Same inputs, same output, every time. LLM scores drift.
2. **Explainability.** Every point traces to a rule. "Docker was in the required
   list and not in your resume" beats "the model felt it was a 72".
3. **Testability.** `test_matching_service.py` has 66 tests. You cannot unit-test
   a vibe.

---

## 11. How recommendations are generated

[`recommendation_service.py`](backend/app/services/recommendation_service.py) is
the third Gemini call, and it runs **last** — after the score exists.

The prompt hands the model the finished analysis:

```text
=== ANALYSIS ALREADY COMPUTED ===
Overall match: 63/100 (Moderate Match)
Required skills matched: 62%
...
Required skills NOT FOUND in the resume:
- Docker
- AWS
- CI/CD
```

and ends with:

```text
Consistency check: your narrative must agree with the computed analysis above.
Do not describe a skill as present if it is listed as not found.
```

Ordering it this way means the model **explains** a decision instead of making
one, so the prose can't contradict the number beside it.

### The safety rules

```text
- Never tell the candidate to claim a skill, tool, employer, degree or year of
  experience that the resume does not support.
- Never predict hiring outcomes, interview chances or ATS behaviour.
- Never state that the candidate lacks a skill. The resume may simply not
  mention it. Say "not found in your resume".
```

That third rule is the subtle one. The tool observes a **document**, not a
person. "Docker isn't in your resume" is a fact; "you don't know Docker" is an
unfounded claim about someone's career.

The same care shows up in the UI: missing skills use neutral styling, never red,
because a gap in a document is not an error.

### Specificity

```text
Bad:  "Add more keywords."
Good: "Your projects section lists FastAPI but doesn't say what the API did —
       add one bullet naming the endpoints you built and who consumed them."
```

The full resume text is included in the prompt so suggestions can quote actual
wording. Generic advice is what makes most resume tools useless.

### Graceful degradation

```python
try:
    narrative = await generate_recommendations(...)
except GeminiError as exc:
    logger.warning("Recommendation step failed, returning score only: %s", exc)
    strengths = []
    keywords = job_requirements.keywords[:10]   # fall back to extracted keywords
```

If this call fails, the user still gets the score, the breakdown, and the skill
lists — everything Python computed. Losing the essay shouldn't lose the
analysis. There's a test for exactly this
(`test_recommendation_failure_still_returns_the_score`).

---

## 12. How the frontend renders the result

### All state in one place

[`page.tsx`](frontend/src/app/page.tsx):

```ts
const [file, setFile] = useState<File | null>(null);
const [jobDescription, setJobDescription] = useState("");
const [isAnalyzing, setIsAnalyzing] = useState(false);
const [result, setResult] = useState<AnalysisResult | null>(null);
const [error, setError] = useState<string | null>(null);
```

Five `useState` calls, passed down as props. No Redux, no Zustand, no Context.
At this size they'd add indirection and remove nothing.

`"use client"` at the top marks this a Client Component — it uses `useState`
and event handlers, which only exist in the browser.

### Preventing double submission

```ts
const canAnalyze = file !== null
  && jobDescriptionLength >= MIN_JOB_DESCRIPTION_CHARS
  && !isAnalyzing;

async function handleAnalyze() {
  if (!canAnalyze || !file) return;   // <-- not redundant
  ...
```

The `disabled` attribute handles the normal case, but a fast double-click can
land before React re-renders. The guard inside the handler is what actually
prevents two requests.

### Three mutually exclusive states

```tsx
{isAnalyzing ? <LoadingPanel /> : null}
{!isAnalyzing && error ? <ErrorPanel message={error} onRetry={...} /> : null}
{!isAnalyzing && result ? <ResultsPanel result={result} /> : null}
```

Loading, error, or results — never two at once. Starting an analysis clears both
`error` and `result` first, so a failed retry never shows stale results above a
fresh error.

### Types mirror the backend

[`src/lib/types.ts`](frontend/src/lib/types.ts) restates the Pydantic response
models in TypeScript. Hand-maintained: at this size, a code-generation step
would cost more than it saves. If you add a field to `AnalysisResponse`, add it
here too.

### Why colours are tokens

[`globals.css`](frontend/src/app/globals.css):

```css
@theme {
  --color-canvas: #fffdf6;
  --color-surface: #faf6e9;
  --color-accent: #ddeb9d;
  --color-primary: #a0c878;
  ...
}
```

Tailwind v4 turns each token into utilities (`bg-canvas`, `text-ink`,
`border-line`). No hex codes are scattered through components, so the palette
changes in one file.

### The score ring

```tsx
const circumference = 2 * Math.PI * radius;
const offset = circumference * (1 - score / 100);
```

A circle's circumference is `2πr`. Set `strokeDasharray` to that and
`strokeDashoffset` to the unfilled remainder, and you get a partial ring — no
charting library, about ten lines of SVG.

---

## 13. What each file does

### `backend/app/core/config.py`

**What this file does:** reads every tunable value from environment variables
into a single `Settings` object, with defaults.

Importing it never fails, even with no `GEMINI_API_KEY` — that's what lets the
test suite import the whole app. The `gemini_configured` property is how the
rest of the code asks whether real AI calls are possible.

### `backend/app/schemas/analysis.py`

**What this file does:** defines every structured shape in the project, in three
groups — what Gemini extracts, what Python computes, what the frontend receives.

The most important detail is `Field(description=...)`: those strings become part
of the JSON Schema sent to Gemini, so they are per-field prompt instructions.

### `backend/app/services/pdf_service.py`

**What this file does:** validates the upload, extracts text with `pypdf`,
normalizes it, and rejects PDFs that can't yield usable text.

Raises `PdfError`, whose messages are written to be shown to users. Handles
encrypted, corrupted, empty and image-only PDFs explicitly.

### `backend/app/services/gemini_service.py`

**What this file does:** the only module that imports the Google SDK. Exposes
one function, `generate_structured(prompt, system_instruction, schema)`, which
returns a validated Pydantic object or raises `GeminiError`.

Also: lazy cached client, `asyncio.to_thread` so the blocking SDK call doesn't
stall the event loop, a raw-JSON fallback when `.parsed` is empty, and
`_classify_error` turning SDK exceptions into user-facing sentences.

### `backend/app/services/extraction_service.py`

**What this file does:** Gemini calls 1 and 2. Builds the prompts that turn
resume text into a `ResumeProfile` and a job description into a
`JobRequirements`.

Pure extraction — no scoring, no comparison, no speculation. Most of the job
prompt is devoted to separating required from preferred skills, because that
boundary drives 65% of the score.

### `backend/app/services/matching_service.py`

**What this file does:** the scoring engine. Normalizes skills, decides what
counts as a match, computes four sub-scores, and combines them.

No network calls, no AI, no randomness. Read this file and you can predict the
output for any input. It carries 66 of the project's 105 tests.

### `backend/app/services/recommendation_service.py`

**What this file does:** Gemini call 3. Assembles a prompt containing the job,
the resume, and the already-computed analysis, then asks for strengths,
experience alignment, recommendations, keywords and a summary.

Its system instruction is the project's main AI-safety surface: no fabrication,
no hiring predictions, no claims about what the candidate doesn't know.

### `backend/app/api/routes.py`

**What this file does:** `GET /health` and `POST /analyze`. Validates inputs,
calls the services in order, and maps known exceptions to HTTP status codes.

Read `analyze` top to bottom for a summary of the entire pipeline. Note the
`asyncio.gather` for concurrent extraction and the `try/except` that keeps the
score when the narrative call fails.

### `backend/app/main.py`

**What this file does:** creates the FastAPI app, adds CORS, mounts the router,
and installs two exception handlers.

The `RequestValidationError` handler flattens FastAPI's nested-list 422 body
into the same `{"detail": "..."}` shape as every other error, so the frontend
has one thing to read. The catch-all handler logs the real exception and returns
a safe message — stack traces must never reach a browser.

### `backend/api/index.py`

**What this file does:** the Vercel entrypoint. Puts the project root on
`sys.path` and re-exports `app.main:app`.

Deliberately trivial: local development and production run the same application
object, and no application code knows it's on Vercel.

### `frontend/src/lib/api.ts`

**What this file does:** builds the `FormData`, sends the request, and converts
every failure mode — offline, timeout, 400, 502, unparseable body — into an
`ApiError` with a user-safe message.

`AbortSignal.any([...])` combines a 90-second timeout with an optional external
cancel signal.

### `frontend/src/app/page.tsx`

**What this file does:** holds all page state and orchestrates the flow: collect
inputs, enable the button, call the API, render exactly one of loading / error /
results.

### `frontend/src/components/ResumeUpload.tsx`

**What this file does:** drag-and-drop plus file picker, with client-side
validation mirroring the backend's rules.

That validation is a convenience, not a security boundary — anything in a
browser can be bypassed, which is why `pdf_service.py` re-checks everything.

Detail worth noting: the file input's value is reset after each change so
selecting the *same* file twice still fires `onChange`.

---

## 14. How the tests work

```bash
cd backend && pytest      # 105 tests, no API key, no network
```

| File | Tests | Covers |
| --- | --- | --- |
| `test_pdf_service.py` | 12 | Validation, extraction, scanned/corrupt PDFs, normalization |
| `test_matching_service.py` | 66 | Normalization, matching, all four sub-scores, weighting, levels |
| `test_gemini_service.py` | 13 | Error classification, `.parsed` vs raw JSON, malformed output |
| `test_api.py` | 14 | Both endpoints, every error path, graceful degradation |

### Tests build their own PDFs

[`tests/pdf_builder.py`](backend/tests/pdf_builder.py) writes raw PDF syntax —
objects, an xref table of byte offsets, a trailer. No binary fixtures in the
repo, no `reportlab` dependency, and the same helper generates
`sample_data/sample_resume.pdf`.

### Mocking Gemini

```python
@pytest.fixture
def mock_gemini(monkeypatch):
    async def fake(prompt, system_instruction, schema):
        return {JobRequirements: FAKE_JOB,
                ResumeProfile: FAKE_RESUME,
                Recommendations: FAKE_RECOMMENDATIONS}[schema]

    monkeypatch.setattr("app.services.extraction_service.generate_structured", fake)
    monkeypatch.setattr("app.services.recommendation_service.generate_structured", fake)
```

Note **both** modules are patched. They each did
`from app.services.gemini_service import generate_structured`, which binds a
name in the importing module — patching `gemini_service` alone would not affect
them. This trips people up constantly.

The fake dispatches on `schema`, so one function serves all three calls.

Because the AI is mocked, the API tests still assert real numbers:

```python
assert body["score_breakdown"]["required_skills"] == 75   # 3 of 4 found
assert body["score_breakdown"]["experience"] == 100       # 7 years vs 5
```

That only works because the score is deterministic Python.

---

## 15. Design decisions worth defending

| Decision | Why | The alternative, and why not |
| --- | --- | --- |
| Python computes the score | Deterministic, explainable, testable | Asking the LLM for a number: drifts run to run, can't be tested |
| Gemini isolated in one module | Swap providers by editing one file | Scattered SDK calls: every change touches everything |
| Structured output + revalidation | Two layers between the model and the score | Parsing prose: breaks the day the model adds a preamble |
| Alias dictionary, not embeddings | Every match points at a line of code | Semantic matching: better recall, unexplainable score |
| Empty categories dropped, not zeroed | A brief job posting shouldn't cost points | Zeroing: penalises the candidate for the recruiter's writing |
| Recommendations run last | Prose can't contradict the number | Running first: narrative and score disagree |
| Narrative failure degrades gracefully | The score is the product | Failing the request: throws away work that succeeded |
| No database in V1 | Nothing needs persisting | Adding Postgres: infrastructure with no feature behind it |
| Client validation mirrors, doesn't replace | Fast feedback; server is the real gate | Trusting the client: trivially bypassed |

---

## Where to start reading

1. [`backend/app/api/routes.py`](backend/app/api/routes.py) — the whole pipeline
   in one function
2. [`backend/app/schemas/analysis.py`](backend/app/schemas/analysis.py) — every
   data shape
3. [`backend/app/services/matching_service.py`](backend/app/services/matching_service.py)
   — the scoring engine
4. [`backend/tests/test_matching_service.py`](backend/tests/test_matching_service.py)
   — the scoring rules, stated as assertions
5. [`frontend/src/app/page.tsx`](frontend/src/app/page.tsx) — the frontend flow
