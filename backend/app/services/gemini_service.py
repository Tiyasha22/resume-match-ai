"""
The one and only place this app talks to Gemini.

Everything else in the backend calls `generate_structured(...)` and gets back
a validated Pydantic object. No other module imports the Google SDK, so if the
API changes, or you want to swap in a different provider, you edit this file
and nothing else.

Key idea: **structured output**. Instead of asking for prose and hoping we can
parse it, we hand Gemini the JSON Schema of a Pydantic model and the API
constrains the model's output to that shape. We then re-validate it ourselves,
because "the API said it would" is not the same as "we checked".
"""

import asyncio
import json
import logging
import time
from typing import Type, TypeVar

from pydantic import BaseModel, ValidationError

from app.core.config import settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class GeminiError(Exception):
    """Any failure talking to Gemini, phrased for the end user."""


# The SDK client is created lazily and cached. Creating it at import time
# would make the whole app (and the test suite) fail without an API key.
_client = None


def get_client():
    """Return a cached google-genai client, creating it on first use."""
    global _client

    if not settings.gemini_configured:
        raise GeminiError(
            "The AI service is not configured on the server. "
            "A GEMINI_API_KEY environment variable is required."
        )

    if _client is None:
        # Imported here rather than at module top so that importing this file
        # never requires the SDK to be installed and configured.
        from google import genai

        _client = genai.Client(api_key=settings.gemini_api_key)

    return _client


# A 429 or 5xx is usually a momentary capacity problem, not a broken request.
# Retrying twice with a short backoff turns most of them into a success the
# user never sees. Anything else (a bad key, a malformed request) will fail
# again identically, so it is raised immediately.
MAX_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = (1.0, 3.0)


def _is_transient(exc: Exception) -> bool:
    text = str(exc).lower()
    return any(
        marker in text
        for marker in ("429", "resource_exhausted", "500", "503", "unavailable", "internal", "deadline", "timeout")
    )


def _classify_error(exc: Exception) -> str:
    """Turn an SDK exception into a message a user can act on."""

    text = str(exc).lower()

    if "429" in text or "resource_exhausted" in text or "rate limit" in text or "quota" in text:
        return (
            "The AI service is busy right now (rate limit reached). "
            "Please wait a moment and try again."
        )
    if "401" in text or "403" in text or "api key" in text or "permission" in text:
        return (
            "The AI service rejected the server's credentials. "
            "Please check the GEMINI_API_KEY configuration."
        )
    if "deadline" in text or "timeout" in text or "504" in text:
        return "The AI service took too long to respond. Please try again."
    if "500" in text or "503" in text or "unavailable" in text or "internal" in text:
        return "The AI service is temporarily unavailable. Please try again shortly."

    return "The AI analysis failed. Please try again in a moment."


def _generate_sync(prompt: str, system_instruction: str, schema: Type[T]) -> T:
    """Blocking Gemini call. Wrapped by the async function below.

    `response_schema` is what makes this reliable: the API is told the exact
    JSON Schema to produce, so we are not parsing free-form text. The SDK also
    hands back `response.parsed`, an already-instantiated Pydantic object.
    """

    # Imported here for the same reason get_client() does it.
    from google.genai import types

    client = get_client()

    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        response_mime_type="application/json",
        response_schema=schema,
        # This app gives the model no tools to call, so automatic function
        # calling is switched off. Leaving it on makes the SDK log a warning
        # on every request.
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        # Note: temperature / top_p / top_k were deprecated in the Gemini API
        # in July 2026, so they are intentionally not set here.
    )

    response = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=config,
            )
            break
        except Exception as exc:  # noqa: BLE001 - SDK raises many exception types
            if _is_transient(exc) and attempt < MAX_ATTEMPTS:
                delay = RETRY_BACKOFF_SECONDS[attempt - 1]
                logger.warning(
                    "Gemini call failed (attempt %d/%d), retrying in %.0fs: %s",
                    attempt, MAX_ATTEMPTS, delay, exc,
                )
                time.sleep(delay)
                continue
            logger.exception("Gemini request failed after %d attempt(s)", attempt)
            raise GeminiError(_classify_error(exc)) from exc

    # Happy path: the SDK already validated and built the object for us.
    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, schema):
        return parsed

    # Fallback: parse the raw text ourselves. This covers SDK versions or
    # responses where `.parsed` is empty but valid JSON came back.
    raw = getattr(response, "text", None)
    if not raw:
        raise GeminiError(
            "The AI service returned an empty response. Please try again."
        )

    try:
        return schema.model_validate_json(raw)
    except (ValidationError, json.JSONDecodeError, ValueError) as exc:
        logger.error("Could not validate Gemini output against %s: %s", schema.__name__, exc)
        raise GeminiError(
            "The AI service returned an unexpected response format. Please try again."
        ) from exc


async def generate_structured(prompt: str, system_instruction: str, schema: Type[T]) -> T:
    """Async wrapper so FastAPI can run several extractions concurrently.

    The google-genai SDK call is blocking, so it is pushed onto a worker thread
    with `asyncio.to_thread`. That lets the resume extraction and the job
    extraction — which do not depend on each other — run at the same time and
    roughly halves the wait the user sees.
    """
    return await asyncio.to_thread(_generate_sync, prompt, system_instruction, schema)
