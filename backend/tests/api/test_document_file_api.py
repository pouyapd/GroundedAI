"""GET /documents/{id}/file: the original file, only for the tenant that uploaded it."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from groundedai.evaluation.pdf_fixture import make_pdf
from tests.conftest import ClientFactory, upload

ADMIN = "admin-key-" + "a" * 30
ACME = "acme-key-" + "b" * 30
BETA = "beta-key-" + "c" * 30


@pytest.fixture
def client(client_factory: ClientFactory) -> TestClient:
    return client_factory(api_key=ADMIN, tenant_api_keys=f"acme={ACME}, beta={BETA}")


def _upload(client: TestClient, name: str, data: bytes) -> str:
    response = upload(client, name, data, "application/pdf", headers={"X-API-Key": ACME})
    assert response.status_code == 202, response.text
    return str(response.json()["id"])


def test_the_original_file_is_returned_inline_and_cannot_run_scripts(client: TestClient) -> None:
    data = make_pdf(["Page one text.", "Page two text."], title="Two pages")
    document_id = _upload(client, 'résumé "<x>".pdf', data)
    response = client.get(f"/api/v1/documents/{document_id}/file", headers={"X-API-Key": ACME})
    assert response.status_code == 200
    assert response.content == data
    assert response.headers["content-type"] == "application/pdf"
    disposition = response.headers["content-disposition"]
    assert disposition.startswith("inline; filename=")
    assert '"<' not in disposition
    assert "é" not in disposition
    assert "sandbox" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "no-store" in response.headers["cache-control"]


def test_another_tenant_cannot_download_the_file(client: TestClient) -> None:
    document_id = _upload(client, "a.pdf", make_pdf(["Private text."], title="A"))
    other = client.get(f"/api/v1/documents/{document_id}/file", headers={"X-API-Key": BETA})
    missing = client.get(f"/api/v1/documents/doc_{'0' * 20}/file", headers={"X-API-Key": BETA})
    assert other.status_code == missing.status_code == 404
    assert other.json()["error"]["code"] == missing.json()["error"]["code"]
    assert client.get(f"/api/v1/documents/{document_id}/file").status_code == 401


def test_a_deleted_documents_file_is_gone(client: TestClient) -> None:
    document_id = _upload(client, "a.pdf", make_pdf(["Text to delete."], title="A"))
    headers = {"X-API-Key": ACME}
    assert client.delete(f"/api/v1/documents/{document_id}", headers=headers).status_code == 204
    gone = client.get(f"/api/v1/documents/{document_id}/file", headers=headers)
    assert gone.status_code == 404
