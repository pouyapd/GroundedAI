"""SEC-003: requests a browser sends for another web site, and DNS rebinding."""

from __future__ import annotations

from tests.conftest import ClientFactory


def _upload(client, **headers: str):  # type: ignore[no-untyped-def]
    text = f"The hotel limit is 140 euros per night. Request {sorted(headers.items())}."
    upload = ("sample.txt", text.encode(), "text/plain")
    return client.post("/api/v1/documents", files={"file": upload}, headers=headers)


def test_a_cross_site_upload_is_refused(client_factory: ClientFactory) -> None:
    client = client_factory()
    response = _upload(client, Origin="https://evil.example")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "cross_site_request"
    response = _upload(client, **{"Sec-Fetch-Site": "cross-site"})
    assert response.status_code == 403
    assert _upload(client, Origin="null").status_code == 403


def test_same_origin_allowed_origins_and_non_browser_clients_pass(
    client_factory: ClientFactory,
) -> None:
    client = client_factory()
    assert _upload(client).status_code == 202  # curl, scripts: no Origin
    assert _upload(client, Origin="http://testserver").status_code == 202  # bundled UI
    assert _upload(client, Origin="http://localhost:5173").status_code == 202  # dev UI
    assert _upload(client, **{"Sec-Fetch-Site": "same-origin"}).status_code == 202


def test_a_cross_site_read_is_not_blocked_but_cors_does_not_expose_it(
    client_factory: ClientFactory,
) -> None:
    client = client_factory()
    response = client.get("/api/v1/documents", headers={"Origin": "https://evil.example"})
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_without_a_key_an_unknown_host_is_refused(client_factory: ClientFactory) -> None:
    client = client_factory()
    response = client.get("/api/v1/documents", headers={"Host": "attacker.example"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "untrusted_host"
    assert client.get("/api/v1/documents", headers={"Host": "localhost:8000"}).status_code == 200
    assert client.get("/api/v1/documents", headers={"Host": "127.0.0.1:8000"}).status_code == 200


def test_with_a_key_the_host_is_not_checked(client_factory: ClientFactory) -> None:
    key = "k" * 32
    client = client_factory(api_key=key)
    response = client.get(
        "/api/v1/documents", headers={"Host": "groundedai.example", "X-API-Key": key}
    )
    assert response.status_code == 200
