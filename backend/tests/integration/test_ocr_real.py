"""Real OCR on a scanned page: RapidOCR with the pinned PP-OCRv5 model, end to end.

Needs the 'ocr' extra and the model (``groundedai models download ocr-latin``) in the directory
named by GROUNDEDAI_TEST_MODELS_DIR; skipped otherwise.
"""

from __future__ import annotations

import io
import os
from pathlib import Path

import pytest

from groundedai.core.errors import EmptyDocument
from groundedai.evaluation.pdf_fixture import make_pdf
from groundedai.ingestion.ocr import RapidOcrEngine
from groundedai.ingestion.parsers import OcrOptions, parse_pdf
from groundedai.models.onnx_models import missing_files
from groundedai.models.registry import model_spec

pytestmark = pytest.mark.ocr
MODELS_DIR = os.environ.get("GROUNDEDAI_TEST_MODELS_DIR")
SENTENCE = "The steam sterilisation cycle runs at 134 degrees Celsius for 3 minutes."


def scanned_pdf(text_pdf: bytes) -> bytes:
    """The PDF's first page as an image-only PDF (what a scanner produces)."""
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(text_pdf)
    try:
        image = document[0].render(scale=200 / 72).to_pil().convert("RGB")
    finally:
        document.close()
    out = io.BytesIO()
    image.save(out, format="PDF", resolution=200)
    return out.getvalue()


def test_a_scanned_page_is_read_by_ocr_with_its_numbers() -> None:
    pytest.importorskip("rapidocr")
    spec = model_spec("ocr-latin", "ocr")
    assert spec is not None
    if not MODELS_DIR or missing_files(Path(MODELS_DIR), spec):
        pytest.skip("GROUNDEDAI_TEST_MODELS_DIR does not hold the ocr-latin model")
    data = scanned_pdf(make_pdf(["Reprocessing Guide\n" + SENTENCE]))
    with pytest.raises(EmptyDocument):  # without OCR the page has no text at all
        parse_pdf(data, max_pages=5, max_chars=100_000, ocr=OcrOptions(engine=None))

    parsed = parse_pdf(
        data,
        max_pages=5,
        max_chars=100_000,
        ocr=OcrOptions(RapidOcrEngine(spec, Path(MODELS_DIR))),
    )
    assert parsed.ocr_pages == [1]
    text = " ".join(parsed.pages[0].text.split())
    assert "134 degrees Celsius" in text
    assert "3 minutes" in text
    assert "sterilisation" in text
