"""Scanned pages through the API: read by OCR, recorded, marked in answers, not read twice.

The OCR engine is a fake (the real one needs the 'ocr' extra and a downloaded model); what is
tested is how OCR text is recorded, searched, marked and kept.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient

from groundedai.evaluation.pdf_fixture import make_pdf
from groundedai.ingestion.ocr import OcrResult
from groundedai.ingestion.parsers import OcrOptions
from tests.conftest import ClientFactory, upload

SCANNED_PAGE_TEXT = (
    "Sterilisation records\nThe steam sterilisation cycle runs at 134 degrees Celsius for "
    "3 minutes for wrapped instruments."
)
PDF = make_pdf(
    [
        "Reprocessing Guide\nInstruments are cleaned before they are sterilised.",
        "",  # a scanned page
    ],
    title="Reprocessing Guide",
)
EDITION_2 = make_pdf(
    [
        "Reprocessing Guide\nInstruments are cleaned before they are sterilised.",
        "",
        "Annex\nRecords are kept for five years.",
    ],
    title="Reprocessing Guide 2",
)


class CountingOcr:
    name = "fake-ocr"

    def __init__(self) -> None:
        self.calls = 0

    def read(self, image: np.ndarray) -> OcrResult:
        self.calls += 1
        return OcrResult(SCANNED_PAGE_TEXT, 0.96, 2)


@pytest.fixture
def ocr_engine(monkeypatch: pytest.MonkeyPatch) -> CountingOcr:
    engine = CountingOcr()

    def options(settings: Any) -> OcrOptions:
        return OcrOptions(engine)

    monkeypatch.setattr("groundedai.services.container.ocr_options", options)
    return engine


@pytest.fixture
def ocr_client(client_factory: ClientFactory, ocr_engine: CountingOcr) -> TestClient:
    # Small chunks, so the text-layer page and the scanned page are separate passages.
    return client_factory(ocr="auto", chunk_size=120, chunk_overlap=0)


def test_a_scanned_page_is_read_by_ocr_searched_and_marked(
    ocr_client: TestClient, ocr_engine: CountingOcr
) -> None:
    created = upload(ocr_client, "guide.pdf", PDF, "application/pdf").json()
    document = ocr_client.get(f"/api/v1/documents/{created['id']}").json()
    assert document["status"] == "ready"
    assert document["ocr_pages"] == [2]
    assert document["pages_without_text"] == []
    assert document["unsearched_reason"] is None
    assert ocr_engine.calls == 1

    answer = ocr_client.post(
        "/api/v1/query",
        json={"question": "At how many degrees Celsius does the steam sterilisation cycle run?"},
    ).json()
    assert answer["status"] == "answered"
    assert "134 degrees Celsius" in answer["answer"]
    cited = [source for source in answer["sources"] if source["cited"]]
    assert cited
    assert all(source["ocr"] and source["page_start"] == 2 for source in cited)

    not_ocr = ocr_client.post(
        "/api/v1/query",
        json={"question": "What happens to instruments before they are sterilised?"},
    ).json()
    page_one = [source for source in not_ocr["sources"] if source["page_end"] == 1]
    assert page_one
    assert not any(source["ocr"] for source in page_one)


def test_ocr_text_is_kept_for_comparison_and_reingestion(
    ocr_client: TestClient, ocr_engine: CountingOcr
) -> None:
    old = upload(ocr_client, "guide.pdf", PDF, "application/pdf").json()
    new = upload(ocr_client, "guide-2.pdf", EDITION_2, "application/pdf").json()
    assert ocr_engine.calls == 2

    comparison = ocr_client.post(
        "/api/v1/documents/compare",
        json={"old_document_id": old["id"], "new_document_id": new["id"]},
    )
    assert comparison.status_code == 200
    assert ocr_engine.calls == 2  # the stored OCR text is used, pages are not read again

    again = ocr_client.post(f"/api/v1/documents/{old['id']}/reingest")
    assert again.status_code in (200, 202)
    assert ocr_client.get(f"/api/v1/documents/{old['id']}").json()["ocr_pages"] == [2]
    assert ocr_engine.calls == 2

    # Deleting the document deletes the text read from it, too.
    uploads = ocr_client.app.state.services.settings.uploads_dir  # type: ignore[attr-defined]
    assert (uploads / f"{old['id']}.ocr.json").is_file()
    assert ocr_client.delete(f"/api/v1/documents/{old['id']}").status_code == 204
    assert not (uploads / f"{old['id']}.ocr.json").exists()
    assert not (uploads / f"{old['id']}.pdf").exists()
