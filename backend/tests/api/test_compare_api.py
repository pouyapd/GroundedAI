"""POST /documents/compare: two editions of one document, compared within one tenant."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from groundedai.evaluation.pdf_fixture import make_pdf
from tests.conftest import ClientFactory, upload

ADMIN = "admin-key-" + "a" * 30
ACME = "acme-key-" + "b" * 30
BETA = "beta-key-" + "c" * 30

OLD_PAGES = [
    "Widget guidance 2099\nThe manufacturer should report serious incidents within 15 days.",
    "Records shall be kept for 10 years. Annex I lists examples.",
]
NEW_PAGES = [
    "Widget guidance 2101\nThe manufacturer shall report serious incidents within 10 days.",
    "Records shall be kept for 10 years. Annex I lists examples. Updates are not new designs.",
]


def _headers(key: str) -> dict[str, str]:
    return {"X-API-Key": key}


@pytest.fixture
def client(client_factory: ClientFactory) -> TestClient:
    return client_factory(api_key=ADMIN, tenant_api_keys=f"acme={ACME}, beta={BETA}")


def _pdf_document(client: TestClient, key: str, name: str, pages: list[str]) -> str:
    data = make_pdf(pages, title=name)
    response = upload(client, name, data, "application/pdf", headers=_headers(key))
    assert response.status_code == 202, response.text
    return str(response.json()["id"])


def _compare(client: TestClient, key: str, old: str, new: str) -> Response:
    body = {"old_document_id": old, "new_document_id": new}
    return client.post("/api/v1/documents/compare", json=body, headers=_headers(key))


def test_two_editions_are_compared_with_pages_and_signals(client: TestClient) -> None:
    old = _pdf_document(client, ACME, "widget-2099.pdf", OLD_PAGES)
    new = _pdf_document(client, ACME, "widget-2101.pdf", NEW_PAGES)
    response = _compare(client, ACME, old, new)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["old_document"]["id"] == old
    assert body["new_document"]["pages"] == 2
    assert len(body["new_document"]["sha256"]) == 64
    kinds = {change["kind"]: change for change in body["changes"]}
    modified = kinds["modified"]
    assert "within 15 days" in modified["old_text"]
    assert "within 10 days" in modified["new_text"]
    assert (modified["old_pages"], modified["new_pages"]) == ([1], [1])
    assert "obligation wording: should -> shall" in modified["signals"]
    added = kinds["added"]
    assert added["new_text"] == "Updates are not new designs."
    assert added["new_pages"] == [2]
    assert body["limitations"]


def test_another_tenants_document_cannot_be_compared(client: TestClient) -> None:
    old = _pdf_document(client, ACME, "widget-2099.pdf", OLD_PAGES)
    mine = _pdf_document(client, BETA, "widget-2101.pdf", NEW_PAGES)
    assert _compare(client, BETA, old, mine).status_code == 404
    assert _compare(client, BETA, mine, old).status_code == 404


def test_a_document_cannot_be_compared_with_itself(client: TestClient) -> None:
    old = _pdf_document(client, ACME, "widget-2099.pdf", OLD_PAGES)
    assert _compare(client, ACME, old, old).status_code == 422


def test_unknown_ids_and_extra_fields_are_rejected(client: TestClient) -> None:
    old = _pdf_document(client, ACME, "widget-2099.pdf", OLD_PAGES)
    missing = "doc_" + "0" * 20
    assert _compare(client, ACME, old, missing).status_code == 404
    body = {"old_document_id": old, "new_document_id": old, "extra": 1}
    response = client.post("/api/v1/documents/compare", json=body, headers=_headers(ACME))
    assert response.status_code == 422
    bad = {"old_document_id": "../etc/passwd", "new_document_id": old}
    response = client.post("/api/v1/documents/compare", json=bad, headers=_headers(ACME))
    assert response.status_code == 422


def test_comparison_needs_an_api_key(client: TestClient) -> None:
    body = {"old_document_id": "doc_" + "0" * 20, "new_document_id": "doc_" + "1" * 20}
    assert client.post("/api/v1/documents/compare", json=body).status_code == 401


def test_pages_without_text_are_named(client: TestClient) -> None:
    old = _pdf_document(client, ACME, "gap-old.pdf", [*OLD_PAGES, ""])
    new = _pdf_document(client, ACME, "gap-new.pdf", NEW_PAGES)
    body = _compare(client, ACME, old, new).json()
    assert body["old_document"]["pages_without_text"] == [3]
    assert body["new_document"]["pages_without_text"] == []
