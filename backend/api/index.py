"""
Vercel entrypoint.

Vercel's Python runtime looks for a file under `api/` and, for an ASGI
framework like FastAPI, expects the application object to be named `app`.
Importing it here keeps all the real code in `app/` where it belongs, and
means local development (`uvicorn app.main:app`) and production run exactly
the same application object.
"""

import sys
from pathlib import Path

# Vercel executes this file from inside api/, so the project root — which is
# where the `app` package lives — has to be on the import path.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.main import app  # noqa: E402

__all__ = ["app"]
