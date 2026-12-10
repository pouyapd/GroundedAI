"""OCR for PDF pages that have no text layer (scanned pages).

Pages are rendered with PDFium and read with RapidOCR: PaddleOCR's PP-OCRv5 mobile models run
with ONNX Runtime, pinned and downloaded once like the other models (``groundedai models
download ocr-latin``). The Latin recognition model reads English and the other languages written
in the Latin alphabet (German, French, Italian, Spanish, Dutch, Portuguese, Nordic languages);
the English model reads English only.

Every page read by OCR is checked: the mean recognition confidence must reach
``min_confidence`` and the page must yield some letters or digits. A page that fails stays in the
list of pages that were not searched, with the reason, instead of contributing doubtful text.
Text read by OCR is never presented as extracted text: the pages are recorded on the document
and every source from them is marked in answers.

Measured on rendered pages of MDCG 2020-3 Rev.1 that also have a text layer (2026-12-08,
200 dpi): 1.0 to 1.6 % character error rate on letters and digits, mean confidence 0.99.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

import numpy as np

from groundedai.core.errors import ProviderUnavailable
from groundedai.ingestion.parsers import OcrOptions
from groundedai.models.onnx_models import file_path, missing_files, sha256_of
from groundedai.models.registry import ModelSpec, model_spec

if TYPE_CHECKING:
    from groundedai.core.config import Settings

# Fewer letters and digits than this on a page read by OCR: nothing usable was read.
MIN_OCR_CHARS = 20


@dataclass(frozen=True, slots=True)
class OcrResult:
    text: str
    confidence: float  # mean over recognised lines, 0 to 1
    lines: int


class OcrEngine(Protocol):
    name: str

    def read(self, image: np.ndarray) -> OcrResult: ...


def acceptable(result: OcrResult, min_confidence: float) -> bool:
    readable = sum(1 for char in result.text if char.isalnum())
    return readable >= MIN_OCR_CHARS and result.confidence >= min_confidence


class RapidOcrEngine:
    """PP-OCRv5 text detection and recognition (no orientation model: lines are upright)."""

    def __init__(self, spec: ModelSpec, models_dir: Path):
        self.spec = spec
        self.models_dir = models_dir
        self.name = spec.name
        self._engine: Any = None
        self._lock = threading.Lock()

    def _load(self) -> Any:
        with self._lock:
            if self._engine is None:
                try:
                    from rapidocr import OCRVersion, RapidOCR
                except ImportError as exc:
                    raise ProviderUnavailable(
                        "OCR needs the 'ocr' extra: pip install -e 'backend[ocr]'"
                    ) from exc
                if missing_files(self.models_dir, self.spec):
                    raise ProviderUnavailable(
                        f"OCR model '{self.spec.name}' is not downloaded. Run: groundedai models "
                        f"download {self.spec.name}"
                    )
                detection, recognition = (
                    file_path(self.models_dir, self.spec, file) for file in self.spec.files
                )
                for path, file in zip((detection, recognition), self.spec.files, strict=True):
                    if sha256_of(path) != file.sha256:
                        raise ProviderUnavailable(
                            f"The file {path} does not match the pinned SHA-256 of OCR model "
                            f"'{self.spec.name}'. Delete it and run: groundedai models download"
                        )
                language = self.spec.name.removeprefix("ocr-")
                self._engine = RapidOCR(
                    params={
                        "Det.model_path": str(detection),
                        "Rec.model_path": str(recognition),
                        "Det.ocr_version": OCRVersion.PPOCRV5,
                        "Rec.ocr_version": OCRVersion.PPOCRV5,
                        "Rec.lang_type": language,
                        "Global.use_cls": False,
                        "Global.log_level": "error",
                    }
                )
            return self._engine

    def read(self, image: np.ndarray) -> OcrResult:
        engine = self._load()
        result = engine(image)
        texts = list(result.txts or ())
        scores = [float(score) for score in (result.scores or ())]
        confidence = sum(scores) / len(scores) if scores else 0.0
        return OcrResult(text="\n".join(texts), confidence=confidence, lines=len(texts))


_ENGINES: dict[tuple[str, Path], RapidOcrEngine] = {}
_ENGINES_LOCK = threading.Lock()


def ocr_options(settings: Settings) -> OcrOptions:
    """OCR as configured; the engine (and its models) loads on the first scanned page."""
    if settings.ocr == "off":
        return OcrOptions(
            engine=None,
            unavailable_reason="OCR is off (GROUNDEDAI_OCR=off), so scanned pages are not read.",
        )
    spec = model_spec(settings.ocr_model, "ocr")
    if spec is None:  # the setting is a Literal of registered names
        raise ProviderUnavailable(f"Unknown OCR model '{settings.ocr_model}'.")
    key = (spec.name, settings.resolved_models_dir)
    with _ENGINES_LOCK:
        engine = _ENGINES.get(key)
        if engine is None:
            engine = _ENGINES[key] = RapidOcrEngine(spec, settings.resolved_models_dir)
    return OcrOptions(
        engine=engine,
        min_confidence=settings.ocr_min_confidence,
        dpi=settings.ocr_dpi,
        max_pages=settings.ocr_max_pages,
    )
