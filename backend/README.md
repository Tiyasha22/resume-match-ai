# Backend — ResumeMatch AI API

FastAPI service. See the [project README](../README.md) for the full picture.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env      # then add your GEMINI_API_KEY
uvicorn app.main:app --reload --port 8000
pytest                    # no API key needed
```

Interactive API docs run at http://127.0.0.1:8000/docs
