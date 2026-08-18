"""
FastAPI application entrypoint.

Run locally with:
    uvicorn app.main:app --reload --port 8000
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.core.config import settings

logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="ResumeMatch AI",
    description=(
        "Analyses how well a resume matches a job description. "
        "Gemini extracts structured facts; Python computes the score."
    ),
    version="1.0.0",
)

# The frontend runs on a different origin (localhost:3000 in dev, a Vercel
# domain in production), so the browser needs explicit permission to call this
# API. There are no cookies or credentials involved.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(router)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    """FastAPI's default 422 body is a nested list the frontend can't display.
    Flatten it to the same {"detail": "..."} shape every other error uses."""

    missing = [
        str(err.get("loc", ["field"])[-1])
        for err in exc.errors()
        if err.get("type") == "missing"
    ]
    if missing:
        detail = f"Missing required field(s): {', '.join(missing)}."
    else:
        detail = "The request was not valid. Please check your inputs and try again."

    return JSONResponse(status_code=422, content={"detail": detail})


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    """Last line of defence: log the real error, show the user a safe one.
    Stack traces must never reach the browser."""

    logging.exception("Unhandled error on %s", request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Something went wrong on our end. Please try again."},
    )


@app.get("/")
async def root() -> dict:
    return {"service": "ResumeMatch AI", "docs": "/docs", "health": "/health"}
