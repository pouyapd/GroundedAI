import socket

import pytest
from fastapi.testclient import TestClient

from tests.conftest import INJECTION_TEXT, SECURITY_TEXT, TRAVEL_TEXT, upload


@pytest.mark.parametrize("mode", ["lexical", "dense", "hybrid"])
def test_query_uses_the_requested_retrieval_mode(client: TestClient, mode: str) -> None:
    """The mode chosen in the UI must reach retrieval, not just change a label."""
    upload(client, "travel.txt", TRAVEL_TEXT.encode())
    upload(client, "security.txt", SECURITY_TEXT.encode())
    body = client.post(
        "/api/v1/query",
        json={
            "question": "What is the hotel limit per night?",
            "retrieval_mode": mode,
            "include_diagnostics": True,
        },
    ).json()
    diagnostics = body["retrieval"]
    assert diagnostics["mode"] == mode
    if mode == "lexical":
        assert diagnostics["lexical_candidates"] > 0
        assert diagnostics["dense_candidates"] == 0
        assert diagnostics["embedding_model"] is None
    elif mode == "dense":
        assert diagnostics["dense_candidates"] > 0
        assert diagnostics["lexical_candidates"] == 0
    else:
        assert diagnostics["lexical_candidates"] > 0
        assert diagnostics["dense_candidates"] > 0
        assert diagnostics["fusion"] == "rrf"
    assert body["sources"], mode


def test_query_passage_count_limits_the_sources(client: TestClient) -> None:
    upload(client, "travel.txt", TRAVEL_TEXT.encode())
    upload(client, "security.txt", SECURITY_TEXT.encode())

    def sources(top_k: int) -> int:
        request = {"question": "hotel limit, passwords", "retrieval_mode": "dense", "top_k": top_k}
        body = client.post("/api/v1/query", json=request).json()
        return len(body["sources"])

    assert sources(1) == 1
    assert sources(2) == 2


def test_query_returns_diagnostics_only_when_requested(client: TestClient) -> None:
    upload(client, "travel.txt", TRAVEL_TEXT.encode())
    question = {"question": "What is the hotel limit per night?"}
    assert client.post("/api/v1/query", json=question).json()["retrieval"] is None
    with_diagnostics = client.post("/api/v1/query", json={**question, "include_diagnostics": True})
    assert with_diagnostics.json()["retrieval"]["mode"] == "hybrid"


def test_query_returns_grounded_answer(client: TestClient) -> None:
    upload(client, "travel.txt", TRAVEL_TEXT.encode())
    response = client.post(
        "/api/v1/query",
        json={
            "question": "What is the hotel limit in capital cities?",
            "include_diagnostics": True,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "answered"
    assert body["provider"]["is_llm"] is False
    assert body["citation_check"]["all_valid"] is True
    assert body["retrieval"]["mode"] == "hybrid"
    cited = [source for source in body["sources"] if source["cited"]]
    assert cited[0]["document_title"] == "Travel Policy"  # first line of the text file
    assert body["timings"]["total_ms"] > 0


def test_query_on_empty_index_abstains(client: TestClient) -> None:
    body = client.post("/api/v1/query", json={"question": "What is the hotel limit?"}).json()
    assert body["status"] == "insufficient_evidence"
    assert body["answer"] is None


def test_query_validation_errors_do_not_echo_input(client: TestClient) -> None:
    for payload in (
        {"question": ""},
        {"question": "ok question", "top_k": 0},
        {"question": "ok question", "unexpected": True},
        {"question": "ok question", "document_ids": ["../../etc"]},
        {"question": "ok question", "retrieval_mode": "magic"},
    ):
        response = client.post("/api/v1/query", json=payload)
        assert response.status_code == 422, payload
        error = response.json()["error"]
        assert error["code"] == "invalid_input"
        assert "../../etc" not in response.text


def test_too_long_question_is_rejected(client: TestClient) -> None:
    response = client.post("/api/v1/query", json={"question": "word " * 300})
    assert response.status_code == 422


def test_retrieve_endpoint_returns_scores(client: TestClient) -> None:
    upload(client, "travel.txt", TRAVEL_TEXT.encode())
    for mode in ("lexical", "dense", "hybrid"):
        body = client.post(
            "/api/v1/retrieve", json={"query": "hotel limit", "retrieval_mode": mode, "top_k": 3}
        ).json()
        assert body["results"], mode
        assert body["diagnostics"]["mode"] == mode
        assert body["results"][0]["rank"] == 1


def test_injected_document_is_flagged_in_response(client: TestClient) -> None:
    upload(client, "supplier.txt", INJECTION_TEXT.encode())
    body = client.post(
        "/api/v1/query", json={"question": "What are the payment terms for suppliers?"}
    ).json()
    assert "PWNED" not in (body["answer"] or "")
    assert any(source["injection_flags"] for source in body["sources"])


def test_unavailable_model_returns_503_without_fallback(client_factory) -> None:  # type: ignore[no-untyped-def]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    client = client_factory(
        generation_provider="ollama", ollama_base_url=f"http://127.0.0.1:{port}"
    )
    upload(client, "travel.txt", TRAVEL_TEXT.encode())
    status = client.get("/api/v1/system/status").json()
    assert status["demo_mode"] is False
    assert status["generation"]["available"] is False
    response = client.post("/api/v1/query", json={"question": "hotel limit in capital cities"})
    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "model_unavailable"
    assert "ollama" in error["message"].lower()
    assert "answer" not in response.json()


def test_unknown_document_filter_is_404(client: TestClient) -> None:
    response = client.post(
        "/api/v1/query", json={"question": "hotel limit", "document_ids": ["doc_" + "a" * 20]}
    )
    assert response.status_code == 404


FAQ_TEXT = """Finance FAQ

How much can I spend on a hotel? Hotel nights are reimbursed up to EUR 120 per night \
in all cities.
"""


def test_query_returns_the_claim_check_with_exact_quotes(client: TestClient) -> None:
    upload(client, "travel.txt", TRAVEL_TEXT.encode())
    body = client.post(
        "/api/v1/query", json={"question": "What is the daily meal allowance?"}
    ).json()
    assert body["status"] == "answered"
    assert body["verification"]["verdict"] == "verified"
    assert body["verification"]["method"].startswith("Lexical")
    claim = body["claims"][0]
    assert claim["status"] == "supported"
    evidence = claim["evidence"][0]
    source = next(s for s in body["sources"] if s["label"] == evidence["label"])
    assert source["text"][evidence["quote_start"] : evidence["quote_end"]] == evidence["quote"]
    assert source["supports_claims"] == [0]
    assert evidence["document_id"] == source["document_id"]


def test_query_reports_disagreeing_documents_with_both_quotes(client: TestClient) -> None:
    upload(client, "travel.txt", TRAVEL_TEXT.encode())
    upload(client, "faq.txt", FAQ_TEXT.encode())
    body = client.post(
        "/api/v1/query", json={"question": "What is the hotel limit per night in capital cities?"}
    ).json()
    (conflict,) = body["conflicts"]
    assert conflict["kind"] == "conflict"
    assert sorted(value for s in conflict["statements"] for value in s["values"]) == [
        "EUR 120",
        "EUR 140",
    ]
    assert len({s["document_id"] for s in conflict["statements"]}) == 2
    assert any("disagree" in warning for warning in body["warnings"])


def test_query_without_disagreement_has_no_conflicts(client: TestClient) -> None:
    upload(client, "travel.txt", TRAVEL_TEXT.encode())
    upload(client, "security.txt", SECURITY_TEXT.encode())
    body = client.post("/api/v1/query", json={"question": "How long must passwords be?"}).json()
    assert body["conflicts"] == []


def test_a_refusal_says_why_no_answer_is_shown(client: TestClient) -> None:
    empty = client.post("/api/v1/query", json={"question": "What is the hotel limit?"}).json()
    assert empty["refusal"]["kind"] == "no_passage"
    assert empty["refusal"]["candidate_passages"] == 0

    upload(client, "travel.txt", TRAVEL_TEXT.encode())
    asked = {"question": "What is the hotel limit for submarine crews?"}
    body = client.post("/api/v1/query", json=asked).json()
    assert body["status"] == "insufficient_evidence"
    refusal = body["refusal"]
    assert refusal["kind"] == "terms_not_found"
    assert any(term.startswith("submarin") for term in refusal["missing_terms"])
    assert refusal["candidate_passages"] == len(body["sources"]) > 0
    assert "submarin" in refusal["message"]
    assert "listed below" in refusal["message"]

    answered = client.post(
        "/api/v1/query", json={"question": "What is the hotel limit in capital cities?"}
    ).json()
    assert answered["status"] == "answered"
    assert answered["refusal"] is None
