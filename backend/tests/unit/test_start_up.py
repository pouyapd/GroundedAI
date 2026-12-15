"""The models are loaded when the server starts, and a missing one does not stop it."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from groundedai.core.config import Settings
from groundedai.core.errors import ProviderUnavailable
from groundedai.main import create_app
from groundedai.services.container import Lazy, Services


def _services(settings: Settings, embed: Any, score: Any) -> Any:
    return SimpleNamespace(
        settings=settings,
        embedding=Lazy(lambda: SimpleNamespace(embeddings=SimpleNamespace(embed_query=embed))),
        reranker=Lazy(lambda: SimpleNamespace(score=score)),
    )


def _settings(tmp_path: Path, **values: Any) -> Settings:
    return Settings(_env_file=None, data_dir=tmp_path, **values)


def test_both_models_are_loaded_at_start_up(tmp_path: Path) -> None:
    asked: list[str] = []
    settings = _settings(tmp_path, embedding_provider="onnx", reranker="cross-encoder")
    Services.load_models(
        _services(
            settings, lambda text: asked.append("embed"), lambda query, texts: asked.append("score")
        )
    )
    assert asked == ["embed", "score"]


def test_nothing_is_loaded_without_local_models(tmp_path: Path) -> None:
    def fail(*args: Any) -> None:
        raise AssertionError("no model is configured")

    settings = _settings(tmp_path, embedding_provider="hashing", reranker="none")
    Services.load_models(_services(settings, fail, fail))


def test_a_missing_model_is_logged_and_does_not_raise(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    def missing(text: str) -> None:
        raise ProviderUnavailable("Model 'x' is not downloaded.")

    settings = _settings(tmp_path, embedding_provider="onnx", reranker="none")
    with caplog.at_level("WARNING", logger="groundedai"):
        Services.load_models(_services(settings, missing, missing))
    assert [record.message for record in caplog.records] == ["models_not_loaded"]


def test_no_thread_is_started_without_local_models(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The browser demo runs the same start-up, and WebAssembly cannot start threads."""

    def no_threads(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr("groundedai.main.threading", SimpleNamespace(Thread=no_threads))
    settings = _settings(tmp_path, quality="light", trusted_hosts=["testserver"])
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").status_code == 200
