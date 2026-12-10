"""Pages without a text layer: recorded at ingestion, shown in the API, named in refusals."""

from __future__ import annotations

from fastapi.testclient import TestClient

from groundedai.evaluation.pdf_fixture import make_pdf
from groundedai.services.qa_service import _page_list
from tests.conftest import upload

PARTLY_SCANNED = make_pdf(
    [
        "Device Classification Guide\nRule 11 covers software intended to provide information "
        "used to take decisions with diagnosis or therapeutic purposes.",
        "",  # a scanned page: an image, no text layer
        "",
        "Annex\nThe manufacturer keeps the technical documentation up to date.",
    ],
    title="Classification Guide",
)


def test_unsearched_pages_are_recorded_and_named_when_no_answer_is_found(
    client: TestClient,
) -> None:
    created = upload(client, "guide.pdf", PARTLY_SCANNED, "application/pdf").json()
    document = client.get(f"/api/v1/documents/{created['id']}").json()
    assert document["status"] == "ready"
    assert document["page_count"] == 4
    assert document["pages_without_text"] == [2, 3]

    refused = client.post(
        "/api/v1/query", json={"question": "What is the sterilisation temperature for implants?"}
    ).json()
    assert refused["status"] == "insufficient_evidence"
    note = [warning for warning in refused["warnings"] if "could not be searched" in warning]
    assert note == [
        "2 page(s) in the documents searched have no text (scanned images that OCR did not "
        "read, figures or blank pages) and could not be searched: "
        '"Classification Guide" (pages 2-3). The answer may be on those pages. '
        "OCR is off (GROUNDEDAI_OCR=off), so scanned pages are not read."
    ]
    assert document["unsearched_reason"] == (
        "OCR is off (GROUNDEDAI_OCR=off), so scanned pages are not read."
    )
    assert document["ocr_pages"] == []

    answered = client.post(
        "/api/v1/query", json={"question": "Which rule covers software for diagnosis decisions?"}
    ).json()
    assert answered["status"] == "answered"
    assert not [warning for warning in answered["warnings"] if "could not be searched" in warning]


def test_text_documents_and_fully_searchable_pdfs_add_no_note(client: TestClient) -> None:
    upload(client, "notes.txt", b"Notes\n\nThe audit is in May.")
    refused = client.post("/api/v1/query", json={"question": "Who signs the release form?"})
    assert not [w for w in refused.json()["warnings"] if "could not be searched" in w]


def test_page_lists_collapse_runs() -> None:
    assert _page_list([4]) == "page 4"
    assert _page_list([7, 2, 5, 6]) == "pages 2, 5-7"
    assert _page_list(list(range(1, 60, 2))).endswith(", ...")
