"""The models GroundedAI can run with ONNX Runtime, pinned to exact files.

Every file is pinned to a repository revision and a SHA-256 hash, so a model cannot change under
an installation (a changed or replaced file is refused, not loaded). Model files are not part of
the package: ``groundedai models download`` fetches them once into ``GROUNDEDAI_MODELS_DIR``;
after that, nothing is downloaded and no document leaves the machine.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

ModelKind = Literal["embedding", "cross-encoder", "ocr"]

HUGGING_FACE = "https://huggingface.co"
MODELSCOPE = "https://www.modelscope.cn/models"


@dataclass(frozen=True, slots=True)
class ModelFile:
    path: str  # path inside the repository
    sha256: str
    size: int


@dataclass(frozen=True, slots=True)
class ModelSpec:
    name: str  # the name used in settings
    repo: str
    revision: str  # commit or release tag
    kind: ModelKind
    # Transformer models: (model, tokenizer). OCR: (text detection, text recognition).
    files: tuple[ModelFile, ...]
    licence: str
    host: str = HUGGING_FACE
    max_length: int = 512
    dim: int = 0  # embedding models: vector size

    @property
    def model(self) -> ModelFile:
        return self.files[0]

    @property
    def tokenizer(self) -> ModelFile:
        return self.files[1]


_BERT_TOKENIZER = ModelFile(
    "tokenizer.json", "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66", 711396
)
_OCR_DETECTION = ModelFile(
    "onnx/PP-OCRv5/det/ch_PP-OCRv5_det_mobile.onnx",
    "4d97c44a20d30a81aad087d6a396b08f786c4635742afc391f6621f5c6ae78ae",
    4819576,
)

MODELS: dict[str, ModelSpec] = {
    spec.name: spec
    for spec in (
        ModelSpec(
            name="BAAI/bge-small-en-v1.5",
            repo="BAAI/bge-small-en-v1.5",
            revision="5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
            kind="embedding",
            files=(
                ModelFile(
                    "onnx/model.onnx",
                    "828e1496d7fabb79cfa4dcd84fa38625c0d3d21da474a00f08db0f559940cf35",
                    133093490,
                ),
                _BERT_TOKENIZER,
            ),
            licence="MIT",
            dim=384,
        ),
        ModelSpec(
            name="cross-encoder/ms-marco-MiniLM-L-6-v2",
            repo="cross-encoder/ms-marco-MiniLM-L6-v2",
            revision="233902d25c440f23af6f7d6e94d2946bac0bee0a",
            kind="cross-encoder",
            files=(
                ModelFile(
                    "onnx/model.onnx",
                    "5d3e70fd0c9ff14b9b5169a51e957b7a9c74897afd0a35ce4bd318150c1d4d4a",
                    91011230,
                ),
                _BERT_TOKENIZER,
            ),
            licence="Apache-2.0",
        ),
        # PaddleOCR PP-OCRv5 mobile models as converted to ONNX by RapidOCR (Apache-2.0).
        ModelSpec(
            name="ocr-latin",
            repo="RapidAI/RapidOCR",
            revision="v3.10.0",
            kind="ocr",
            host=MODELSCOPE,
            files=(
                _OCR_DETECTION,
                ModelFile(
                    "onnx/PP-OCRv5/rec/latin_PP-OCRv5_rec_mobile.onnx",
                    "b20bd37c168a570f583afbc8cd7925603890efbcdc000a59e22c269d160b5f5a",
                    7904513,
                ),
            ),
            licence="Apache-2.0",
        ),
        ModelSpec(
            name="ocr-en",
            repo="RapidAI/RapidOCR",
            revision="v3.10.0",
            kind="ocr",
            host=MODELSCOPE,
            files=(
                _OCR_DETECTION,
                ModelFile(
                    "onnx/PP-OCRv5/rec/en_PP-OCRv5_rec_mobile.onnx",
                    "c3461add59bb4323ecba96a492ab75e06dda42467c9e3d0c18db5d1d21924be8",
                    7872351,
                ),
            ),
            licence="Apache-2.0",
        ),
    )
}


def model_dir(models_dir: Path, spec: ModelSpec) -> Path:
    return models_dir / spec.repo.replace("/", "--") / spec.revision


def file_path(models_dir: Path, spec: ModelSpec, file: ModelFile) -> Path:
    return model_dir(models_dir, spec) / file.path


def missing_files(models_dir: Path, spec: ModelSpec) -> list[ModelFile]:
    return [
        file
        for file in spec.files
        if not file_path(models_dir, spec, file).is_file()
        or file_path(models_dir, spec, file).stat().st_size != file.size
    ]


def model_spec(name: str, kind: ModelKind) -> ModelSpec | None:
    spec = MODELS.get(name)
    return spec if spec is not None and spec.kind == kind else None
