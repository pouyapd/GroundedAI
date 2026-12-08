"""Model downloads are pinned: a file is installed only if its size and SHA-256 match."""

from __future__ import annotations

import hashlib
from pathlib import Path

import httpx
import pytest

from groundedai.core.errors import ProviderUnavailable
from groundedai.models.download import DownloadError, download_models, file_url
from groundedai.models.onnx_models import OnnxCrossEncoder, file_path, missing_files
from groundedai.models.registry import MODELS, ModelFile, ModelSpec

MODEL_BYTES = b"pretend onnx model"
TOKENIZER_BYTES = b'{"pretend": "tokenizer"}'


def _spec() -> ModelSpec:
    def pinned(path: str, data: bytes) -> ModelFile:
        return ModelFile(path, hashlib.sha256(data).hexdigest(), len(data))

    return ModelSpec(
        name="test/tiny",
        repo="test/tiny",
        revision="0" * 40,
        kind="cross-encoder",
        files=(pinned("onnx/model.onnx", MODEL_BYTES), pinned("tokenizer.json", TOKENIZER_BYTES)),
        max_length=32,
        licence="MIT",
    )


def _client(served: dict[str, bytes]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        body = served.get(str(request.url))
        return httpx.Response(200, content=body) if body is not None else httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_pinned_files_are_downloaded_once_into_the_models_directory(tmp_path: Path) -> None:
    spec = _spec()
    served = {
        file_url(spec, spec.model): MODEL_BYTES,
        file_url(spec, spec.tokenizer): TOKENIZER_BYTES,
    }
    written = download_models([spec], tmp_path, client=_client(served), progress=lambda _: None)
    assert len(written) == 2
    assert missing_files(tmp_path, spec) == []
    assert file_path(tmp_path, spec, spec.model).read_bytes() == MODEL_BYTES
    # a second run downloads nothing
    assert download_models([spec], tmp_path, client=_client({}), progress=lambda _: None) == []


@pytest.mark.parametrize(
    "served_model", [b"pretend onnx modeX", b"pretend onnx model, but longer than pinned"]
)
def test_a_changed_file_is_refused_and_not_left_behind(tmp_path: Path, served_model: bytes) -> None:
    spec = _spec()
    served = {
        file_url(spec, spec.model): served_model,
        file_url(spec, spec.tokenizer): TOKENIZER_BYTES,
    }
    with pytest.raises(DownloadError):
        download_models([spec], tmp_path, client=_client(served), progress=lambda _: None)
    model = file_path(tmp_path, spec, spec.model)
    assert not model.exists()
    assert not model.with_name(model.name + ".part").exists()


def test_a_model_that_is_not_downloaded_explains_how_to_get_it(tmp_path: Path) -> None:
    encoder = OnnxCrossEncoder(MODELS["cross-encoder/ms-marco-MiniLM-L-6-v2"], tmp_path)
    with pytest.raises(ProviderUnavailable, match="groundedai models download"):
        encoder.score("question", ["passage"])


def test_a_file_replaced_after_download_is_not_loaded(tmp_path: Path) -> None:
    spec = _spec()
    for file in spec.files:  # right sizes, wrong contents
        path = file_path(tmp_path, spec, file)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"\0" * file.size)
    with pytest.raises(ProviderUnavailable, match="does not match the pinned SHA-256"):
        OnnxCrossEncoder(spec, tmp_path).score("question", ["passage"])
