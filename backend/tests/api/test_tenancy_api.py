"""Tenant isolation and operator-only endpoints.

Two member keys (tenants ``acme`` and ``beta``) and the operator key (tenant ``default``) share
one server. Every document endpoint must behave, for another tenant's document, exactly as for a
document that does not exist; search must never return another tenant's passages.
"""

from __future__ import annotations

import hashlib

import pytest
from fastapi.testclient import TestClient

from groundedai.core.config import Settings
from groundedai.ingestion.validation import document_id_for
from groundedai.security.keys import parse_tenant_keys
from tests.conftest import SECURITY_TEXT, TRAVEL_TEXT, ClientFactory, upload

ADMIN = "admin-key-" + "a" * 30
ACME = "acme-key-" + "b" * 30
BETA = "beta-key-" + "c" * 30
BETA_DIGEST = hashlib.sha256(BETA.encode()).hexdigest()


def _headers(key: str) -> dict[str, str]:
    return {"X-API-Key": key}


@pytest.fixture
def client(client_factory: ClientFactory) -> TestClient:
    # beta's key is configured by its digest only, as an operator would store it.
    return client_factory(api_key=ADMIN, tenant_api_keys=f"acme={ACME}, beta=sha256:{BETA_DIGEST}")


def _ready_document(client: TestClient, key: str, name: str, text: str) -> str:
    response = upload(client, name, text.encode(), headers=_headers(key))
    assert response.status_code == 202, response.text
    document_id = str(response.json()["id"])
    status = client.get(f"/api/v1/documents/{document_id}", headers=_headers(key)).json()
    assert status["status"] == "ready"
    return document_id


def test_the_same_file_is_a_separate_document_in_each_tenant(client: TestClient) -> None:
    acme_id = _ready_document(client, ACME, "travel.txt", TRAVEL_TEXT)
    beta_id = _ready_document(client, BETA, "travel.txt", TRAVEL_TEXT)
    assert acme_id != beta_id
    # Within one tenant the duplicate is still refused.
    again = upload(client, "travel.txt", TRAVEL_TEXT.encode(), headers=_headers(ACME))
    assert again.status_code == 409
    assert again.json()["error"]["details"]["document_id"] == acme_id


def test_another_tenants_document_is_reported_as_missing(client: TestClient) -> None:
    acme_id = _ready_document(client, ACME, "travel.txt", TRAVEL_TEXT)
    _ready_document(client, BETA, "security.txt", SECURITY_TEXT)
    beta = _headers(BETA)

    listing = client.get("/api/v1/documents", headers=beta).json()
    assert [item["id"] for item in listing["items"]] != []
    assert listing["total"] == 1
    assert acme_id not in {item["id"] for item in listing["items"]}

    missing = "doc_" + "0" * 20
    for path in (f"/api/v1/documents/{acme_id}", f"/api/v1/documents/{acme_id}/chunks"):
        foreign = client.get(path, headers=beta)
        unknown = client.get(path.replace(acme_id, missing), headers=beta)
        assert foreign.status_code == unknown.status_code == 404
        assert foreign.json()["error"]["code"] == unknown.json()["error"]["code"]

    assert client.post(f"/api/v1/documents/{acme_id}/reingest", headers=beta).status_code == 404
    assert client.delete(f"/api/v1/documents/{acme_id}", headers=beta).status_code == 404
    # Nothing happened to acme's document.
    assert client.get(f"/api/v1/documents/{acme_id}", headers=_headers(ACME)).status_code == 200

    scoped = client.post(
        "/api/v1/query",
        json={"question": "What is the hotel limit per night?", "document_ids": [acme_id]},
        headers=beta,
    )
    assert scoped.status_code == 404
    assert scoped.json()["error"]["details"]["missing"] == [acme_id]
    retrieve = client.post(
        "/api/v1/retrieve", json={"query": "hotel limit", "document_ids": [acme_id]}, headers=beta
    )
    assert retrieve.status_code == 404


def test_search_never_returns_another_tenants_passages(client: TestClient) -> None:
    acme_id = _ready_document(client, ACME, "travel.txt", TRAVEL_TEXT)
    beta_id = _ready_document(client, BETA, "security.txt", SECURITY_TEXT)
    admin_id = _ready_document(client, ADMIN, "travel-admin.txt", TRAVEL_TEXT + "\nAdmin copy.")

    # beta asks a question that only acme's (and the operator's) documents answer.
    answer = client.post(
        "/api/v1/query",
        json={"question": "What is the hotel limit per night?"},
        headers=_headers(BETA),
    ).json()
    assert {source["document_id"] for source in answer["sources"]} <= {beta_id}
    assert "140" not in (answer.get("answer") or "")
    for mode in ("lexical", "dense", "hybrid"):
        results = client.post(
            "/api/v1/retrieve",
            json={"query": "hotel limit per night EUR 140", "retrieval_mode": mode},
            headers=_headers(BETA),
        ).json()["results"]
        assert {item["document_id"] for item in results} <= {beta_id}, mode

    # acme's answer comes from acme's own document only.
    acme_answer = client.post(
        "/api/v1/query",
        json={"question": "What is the hotel limit per night?"},
        headers=_headers(ACME),
    ).json()
    assert acme_answer["status"] == "answered"
    assert {source["document_id"] for source in acme_answer["sources"]} == {acme_id}
    # The operator key is the default tenant, not a view of every tenant.
    admin_answer = client.post(
        "/api/v1/query",
        json={"question": "What is the hotel limit per night?"},
        headers=_headers(ADMIN),
    ).json()
    assert {source["document_id"] for source in admin_answer["sources"]} == {admin_id}


def test_member_keys_cannot_use_operator_endpoints(client: TestClient) -> None:
    for key in (ACME, BETA):
        member = _headers(key)
        for method, path in (
            ("GET", "/api/v1/metrics"),
            ("GET", "/api/v1/metrics/prometheus"),
            ("GET", "/api/v1/documents/reindex"),
            ("POST", "/api/v1/documents/reindex"),
            ("POST", "/api/v1/evaluations/runs"),
        ):
            response = client.request(method, path, headers=member)
            assert response.status_code == 403, (method, path)
            assert response.json()["error"]["code"] == "forbidden"
        # Published benchmark reports describe the software, not anyone's data.
        assert client.get("/api/v1/evaluations/reports", headers=member).status_code == 200
    operator = _headers(ADMIN)
    assert client.get("/api/v1/metrics", headers=operator).status_code == 200
    assert client.get("/api/v1/documents/reindex", headers=operator).status_code == 200


def test_wrong_keys_are_refused_and_rate_limited(client_factory: ClientFactory) -> None:
    client = client_factory(
        api_key=ADMIN,
        tenant_api_keys=f"acme={ACME}",
        rate_limit_enabled=True,
        rate_limit_auth_failures_per_minute=3,
    )
    for _ in range(3):
        assert client.get("/api/v1/documents", headers=_headers("guess")).status_code == 401
    limited = client.get("/api/v1/documents", headers=_headers("guess"))
    assert limited.status_code == 429
    assert int(limited.headers["retry-after"]) >= 1
    # A valid key from another client address is unaffected (same address here: the valid key
    # still works because only failures consume the failure budget).
    assert client.get("/api/v1/documents", headers=_headers(ACME)).status_code == 200


def test_default_tenant_keeps_the_document_ids_it_had_before_tenants() -> None:
    digest = "ab" * 32
    assert document_id_for(digest) == f"doc_{digest[:20]}"
    assert document_id_for(digest, "acme") != document_id_for(digest)
    assert document_id_for(digest, "acme") != document_id_for(digest, "beta")


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("acme", "is not tenant=key"),
        ("Acme=" + "x" * 30, "a tenant name has"),
        ("acme=" + "x" * 30 + ",beta=" + "x" * 30, "repeats a key"),
    ],
)
def test_malformed_tenant_keys_are_refused_without_echoing_them(value: str, message: str) -> None:
    with pytest.raises(ValueError, match=message) as error:
        parse_tenant_keys(value)
    assert "x" * 30 not in str(error.value)


def test_settings_reject_unsafe_key_configurations(make_settings) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ValueError, match="needs GROUNDEDAI_API_KEY"):
        make_settings(tenant_api_keys=f"acme={ACME}")
    with pytest.raises(ValueError, match="must differ"):
        make_settings(api_key=ADMIN, tenant_api_keys=f"acme={ADMIN}")
    with pytest.raises(ValueError, match="at least 24 characters in production") as error:
        make_settings(env="production", api_key=ADMIN, tenant_api_keys="acme=short-key")
    assert "short-key" not in str(error.value)
    # A digest cannot be checked for length, so it is accepted.
    settings: Settings = make_settings(
        env="production", api_key=ADMIN, tenant_api_keys=f"beta=sha256:{BETA_DIGEST}"
    )
    assert settings.multi_tenant


def test_access_log_names_the_tenant_and_never_the_key(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level("INFO", logger="groundedai"):
        client.get("/api/v1/documents", headers=_headers(ACME))
    records = [record for record in caplog.records if record.getMessage() == "http_request"]
    assert records
    assert records[-1].__dict__.get("tenant") == "acme"
    assert all(ACME not in str(record.__dict__) for record in caplog.records)


def test_whoami_reports_tenant_and_role(client: TestClient) -> None:
    assert client.get("/api/v1/whoami").status_code == 401
    assert client.get("/api/v1/whoami", headers=_headers(BETA)).json() == {
        "tenant": "beta",
        "role": "member",
        "auth_required": True,
    }
    assert client.get("/api/v1/whoami", headers=_headers(ADMIN)).json()["role"] == "admin"
    assert client.get("/api/v1/system/status").json()["multi_tenant"] is True
