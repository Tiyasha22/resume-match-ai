"""
The Gemini wrapper, tested without any network access.

We are testing our own error handling and validation logic — not Google's SDK.
"""

import pytest
from pydantic import BaseModel

from app.core.config import settings
from app.services import gemini_service
from app.services.gemini_service import GeminiError, _classify_error, _generate_sync


class Tiny(BaseModel):
    name: str
    count: int


# --- configuration ---------------------------------------------------------


def test_missing_api_key_raises_a_clear_error(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(gemini_service, "_client", None)
    with pytest.raises(GeminiError, match="GEMINI_API_KEY"):
        gemini_service.get_client()


# --- error classification --------------------------------------------------


@pytest.mark.parametrize(
    "raw,expected_fragment",
    [
        ("429 RESOURCE_EXHAUSTED", "rate limit"),
        ("Quota exceeded for requests", "rate limit"),
        ("403 PERMISSION_DENIED: API key not valid", "credentials"),
        ("504 Deadline exceeded", "took too long"),
        ("503 Service Unavailable", "temporarily unavailable"),
        ("something nobody anticipated", "failed"),
    ],
)
def test_errors_are_translated_for_users(raw, expected_fragment):
    """Users should never see an SDK exception string."""
    assert expected_fragment in _classify_error(Exception(raw)).lower()


# --- response handling -----------------------------------------------------


class FakeResponse:
    def __init__(self, parsed=None, text=None):
        self.parsed = parsed
        self.text = text


def _patch_client(monkeypatch, response):
    """Stand in for the google-genai client with something that returns
    exactly what we want to test the handling of."""

    class FakeModels:
        def generate_content(self, model, contents, config):
            if isinstance(response, Exception):
                raise response
            return response

    class FakeClient:
        models = FakeModels()

    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(gemini_service, "_client", FakeClient())


def test_uses_the_sdk_parsed_object_when_available(monkeypatch):
    expected = Tiny(name="a", count=1)
    _patch_client(monkeypatch, FakeResponse(parsed=expected))
    assert _generate_sync("p", "s", Tiny) is expected


def test_falls_back_to_parsing_raw_json(monkeypatch):
    """Some responses come back as text with `.parsed` empty."""
    _patch_client(monkeypatch, FakeResponse(parsed=None, text='{"name": "b", "count": 2}'))
    result = _generate_sync("p", "s", Tiny)
    assert result.name == "b" and result.count == 2


def test_malformed_json_is_handled_gracefully(monkeypatch):
    _patch_client(monkeypatch, FakeResponse(parsed=None, text="I'm afraid I can't do that"))
    with pytest.raises(GeminiError, match="unexpected response format"):
        _generate_sync("p", "s", Tiny)


def test_json_missing_required_fields_is_rejected(monkeypatch):
    """Valid JSON in the wrong shape must not slip through."""
    _patch_client(monkeypatch, FakeResponse(parsed=None, text='{"name": "c"}'))
    with pytest.raises(GeminiError, match="unexpected response format"):
        _generate_sync("p", "s", Tiny)


def test_empty_response_is_handled(monkeypatch):
    _patch_client(monkeypatch, FakeResponse(parsed=None, text=""))
    with pytest.raises(GeminiError, match="empty response"):
        _generate_sync("p", "s", Tiny)


def test_sdk_exception_becomes_a_user_facing_error(monkeypatch):
    _patch_client(monkeypatch, RuntimeError("429 RESOURCE_EXHAUSTED"))
    with pytest.raises(GeminiError, match="rate limit"):
        _generate_sync("p", "s", Tiny)
