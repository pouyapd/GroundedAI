"""OCR of pages without a text layer (the OCR engine is replaced by a fake)."""

from __future__ import annotations

import numpy as np
import pytest

from groundedai.core.errors import EmptyDocument, ProviderUnavailable
from groundedai.evaluation.pdf_fixture import make_pdf
from groundedai.ingestion.ocr import OcrResult, acceptable
from groundedai.ingestion.parsers import OcrOptions, parse_pdf

PARTLY_SCANNED = make_pdf(
    [
        "Sterilisation Guide\nSteam sterilisation is validated for each load type.",
        "",  # scanned: no text layer
        "",
        "Annex\nRecords are kept for ten years.",
    ]
)
SCANNED_ONLY = make_pdf(["", ""])


class FakeOcr:
    name = "fake-ocr"

    def __init__(self, text: str = "", confidence: float = 0.97, fail: bool = False):
        self.text = text
        self.confidence = confidence
        self.fail = fail
        self.shapes: list[tuple[int, ...]] = []

    def read(self, image: np.ndarray) -> OcrResult:
        if self.fail:
            raise ProviderUnavailable("OCR model 'ocr-latin' is not downloaded.")
        self.shapes.append(image.shape)
        return OcrResult(self.text, self.confidence, 1 if self.text else 0)


def test_scanned_pages_are_read_by_ocr_and_recorded_as_such() -> None:
    engine = FakeOcr("The exposure time at 134 degrees Celsius is 3 minutes.")
    parsed = parse_pdf(
        PARTLY_SCANNED, max_pages=50, max_chars=100_000, ocr=OcrOptions(engine, dpi=100)
    )
    assert parsed.ocr_pages == [2, 3]
    assert parsed.pages_without_text == []
    assert parsed.ocr_note is None
    assert "134 degrees Celsius" in parsed.pages[1].text
    assert parsed.pages[0].text.startswith("Sterilisation Guide")  # text layer kept as is
    # A rendered page: height x width x colour channels, at the requested resolution.
    assert len(engine.shapes) == 2
    assert engine.shapes[0][2] in (3, 4)
    assert 700 < engine.shapes[0][0] < 1200  # A4/Letter height at 100 dpi


def test_a_page_ocr_cannot_read_reliably_stays_unsearched_with_the_reason() -> None:
    engine = FakeOcr("Th3 exp0sure t1me", confidence=0.41)
    parsed = parse_pdf(PARTLY_SCANNED, max_pages=50, max_chars=100_000, ocr=OcrOptions(engine))
    assert parsed.ocr_pages == []
    assert parsed.pages_without_text == [2, 3]
    assert parsed.ocr_note is not None
    assert "could not read 2 page(s) reliably" in parsed.ocr_note
    assert all("Th3" not in page.text for page in parsed.pages)  # doubtful text is not used


def test_the_ocr_page_limit_is_explained() -> None:
    engine = FakeOcr("The exposure time at 134 degrees Celsius is 3 minutes.")
    parsed = parse_pdf(
        PARTLY_SCANNED, max_pages=50, max_chars=100_000, ocr=OcrOptions(engine, max_pages=1)
    )
    assert parsed.ocr_pages == [2]
    assert parsed.pages_without_text == [3]
    assert parsed.ocr_note is not None
    assert "limited to 1 pages" in parsed.ocr_note


def test_pages_read_before_are_not_read_again() -> None:
    engine = FakeOcr("should not be used")
    known = {2: "Stored OCR text of page two.", 3: "Stored OCR text of page three."}
    parsed = parse_pdf(
        PARTLY_SCANNED, max_pages=50, max_chars=100_000, ocr=OcrOptions(engine, known=known)
    )
    assert engine.shapes == []
    assert parsed.pages[1].text == "Stored OCR text of page two."
    assert parsed.ocr_pages == [2, 3]


def test_ocr_off_or_unavailable_says_why_scanned_pages_were_not_read() -> None:
    off = parse_pdf(PARTLY_SCANNED, max_pages=50, max_chars=100_000)
    assert off.pages_without_text == [2, 3]
    assert off.ocr_pages == []
    assert off.ocr_note is not None
    assert "OCR is off" in off.ocr_note

    missing = parse_pdf(
        PARTLY_SCANNED, max_pages=50, max_chars=100_000, ocr=OcrOptions(FakeOcr(fail=True))
    )
    assert missing.pages_without_text == [2, 3]
    assert missing.ocr_note is not None
    assert "not downloaded" in missing.ocr_note

    with pytest.raises(EmptyDocument) as raised:
        parse_pdf(SCANNED_ONLY, max_pages=50, max_chars=100_000)
    assert "OCR is off" in raised.value.message


def test_a_fully_scanned_pdf_is_indexed_from_ocr_text() -> None:
    engine = FakeOcr("Records are kept for ten years after the last device was made.")
    parsed = parse_pdf(SCANNED_ONLY, max_pages=50, max_chars=100_000, ocr=OcrOptions(engine))
    assert parsed.ocr_pages == [1, 2]
    assert parsed.pages_without_text == []


def test_acceptable_needs_confidence_and_some_letters() -> None:
    assert acceptable(OcrResult("Records are kept for ten years.", 0.9, 1), 0.8)
    assert not acceptable(OcrResult("Records are kept for ten years.", 0.7, 1), 0.8)
    assert not acceptable(OcrResult("— .. —", 0.99, 1), 0.8)


BODIES = (
    "Widgets placed on the market carry a label.",
    "The manufacturer keeps records for ten years.",
    "Serious incidents are reported within 15 days.",
    "Software updates are validated before release.",
    "Annex I lists the classification rules.",
)


class PagedOcr:
    """A scanner's pages: the same running header, a body and the printed page number."""

    name = "paged-ocr"

    def __init__(self) -> None:
        self.page = 0

    def read(self, image: np.ndarray) -> OcrResult:
        self.page += 1
        text = f"MDCG 2099-1 rev.1\n{BODIES[self.page - 1]}\n{self.page}"
        return OcrResult(text, 0.97, 3)


def test_running_headers_and_page_numbers_of_scanned_pages_are_removed() -> None:
    # Found with scripts/eval_scanned.py: the clean-up ran before OCR, so the running header
    # of every scanned page was glued to the first sentence of the page and quoted in answers
    # ("MDCG 2019-16 rev.1 be kept to a minimum ...").
    scanned = make_pdf(["", "", "", "", ""])
    parsed = parse_pdf(
        scanned, max_pages=50, max_chars=100_000, cleanup="v2", ocr=OcrOptions(PagedOcr())
    )
    assert parsed.ocr_pages == [1, 2, 3, 4, 5]
    for number, page in enumerate(parsed.pages, start=1):
        assert page.text == BODIES[number - 1]


def test_cleaning_scanned_pages_leaves_the_text_pages_as_they_were() -> None:
    engine = FakeOcr("Validation\nEach load type is validated before use.")
    with_ocr = parse_pdf(
        PARTLY_SCANNED, max_pages=50, max_chars=100_000, cleanup="v2", ocr=OcrOptions(engine)
    )
    without = parse_pdf(
        PARTLY_SCANNED, max_pages=50, max_chars=100_000, cleanup="v2", ocr=OcrOptions(None)
    )
    assert with_ocr.ocr_pages == [2, 3]
    assert [with_ocr.pages[i].text for i in (0, 3)] == [without.pages[i].text for i in (0, 3)]
    assert "Each load type is validated before use." in with_ocr.pages[1].text
