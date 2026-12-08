"""Model server URLs in messages: no credentials (SEC-004)."""

from __future__ import annotations

import httpx

from groundedai.core.config import Settings
from groundedai.core.net import display_url, network_disclosure
from groundedai.generation.providers import check_generation_provider, translate_provider_error

SECRET_URL = "http://alice:s3cret-token@models.internal:11434/ollama?key=abc#frag"


def test_display_url_drops_user_password_query_and_fragment() -> None:
    assert display_url(SECRET_URL) == "http://models.internal:11434/ollama"
    assert display_url("http://localhost:11434") == "http://localhost:11434"
    assert display_url("http://u:p@[::1]:11434/") == "http://[::1]:11434/"


def test_provider_errors_and_status_never_show_credentials() -> None:
    settings = Settings(ollama_base_url=SECRET_URL, generation_provider="ollama")
    error = translate_provider_error(httpx.ConnectError("refused"), settings)
    assert error is not None
    assert "s3cret" not in str(error)
    assert "alice" not in str(error)
    assert "models.internal:11434" in str(error)
    status = check_generation_provider(settings, timeout_s=0.01)
    assert "s3cret" not in status.detail
    assert "alice" not in status.detail
    assert "key=abc" not in status.detail


def test_the_disclosure_still_names_a_network_server() -> None:
    assert "network address" in network_disclosure(SECRET_URL, "questions")
    assert network_disclosure("http://127.0.0.1:11434", "questions") == ""
