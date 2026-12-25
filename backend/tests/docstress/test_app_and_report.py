"""The local web API and the report's case assembly."""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from docstress.app import create_app, probe_http_target
from docstress.case import make_case, replay
from docstress.edits import generate_variants
from docstress.execution import RunCancelled, execute, plan_run
from docstress.model import builtin_suite
from docstress.report import build_report, case_from_report
from docstress.runner import TargetSpec, run_suite
from docstress.serve import make_server

SUITE = builtin_suite("arden_hx200")
LOCAL = "http://127.0.0.1:8770"


def test_case_from_report_equals_the_saved_case() -> None:
    variants = [v for v in generate_variants(SUITE) if v.fact == "clearance"]
    run = run_suite(SUITE, [TargetSpec("naive")], variants)
    report = build_report(run)
    failures = [r for r in run.results if not r.diagnosis.passed]
    assert failures
    for result in failures:
        direct = make_case(
            SUITE,
            TargetSpec("naive"),
            run.targets["naive"]["describe"],
            result,
            run.documents[result.variant.id],
        )
        assembled = case_from_report(report, result.key)
        assert assembled == direct
        assert result.variant.id in report["pages"]
    assert replay(case_from_report(report, failures[0].key)).reproduced


def test_api_runs_a_suite_and_returns_the_report() -> None:
    client = TestClient(create_app(), base_url=LOCAL)
    info = client.get("/api/info").json()
    assert info["suites"][0]["id"] == "arden_hx200"
    assert "grounded" in {t["name"] for t in info["targets"]}
    started = client.post(
        "/api/runs",
        json={"targets": ["reference", "naive"], "facts": ["weight"], "families": ["value_change"]},
    )
    assert started.status_code == 202
    run_id = started.json()["id"]
    for _ in range(200):
        status = client.get(f"/api/runs/{run_id}").json()
        if status["status"] != "running":
            break
        time.sleep(0.05)
    assert status["status"] == "finished", status
    report = client.get(f"/api/runs/{run_id}/report").json()
    assert report["targets"]["reference"]["overall"]["failures"] == 0
    assert {r["variant"] for r in report["results"]} == {"original", "value_change/weight"}


def test_api_rejects_unknown_targets_and_replays_cases() -> None:
    client = TestClient(create_app(), base_url=LOCAL)
    assert client.post("/api/runs", json={"targets": ["http"]}).status_code == 422
    assert client.post("/api/runs", json={"targets": ["nope"]}).status_code == 422
    assert client.post("/api/replay", json={"format": "x"}).status_code == 422


def test_browser_entry_points_round_trip_json() -> None:
    import json

    from docstress.browser import info_json, replay_json, run_json

    assert json.loads(info_json())["suites"]
    seen: list[dict[str, Any]] = []
    report = json.loads(
        run_json(
            json.dumps(
                {"targets": ["naive"], "facts": ["clearance"], "families": ["boundary_shift"]}
            ),
            lambda message: seen.append(json.loads(message)),
        )
    )
    assert seen[0]["done"] == 0
    assert seen[-1]["done"] == seen[-1]["total"]
    # The live counts end where the report does.
    overall = report["targets"]["naive"]["overall"]
    assert seen[-1]["tally"]["naive"] == {"tests": overall["tests"], "failed": overall["failures"]}
    failing = next(r for r in report["results"] if not r["passed"])
    replayed = json.loads(replay_json(json.dumps(case_from_report(report, failing["key"]))))
    assert replayed["reproduced"]


def _wait(client: TestClient, run_id: str) -> dict[str, Any]:
    for _ in range(400):
        status: dict[str, Any] = client.get(f"/api/runs/{run_id}").json()
        if status["status"] != "running":
            return status
        time.sleep(0.05)
    raise AssertionError("the run did not end")


def test_reports_keep_the_original_page_text() -> None:
    variants = [v for v in generate_variants(SUITE) if v.fact == "warranty"]
    report = build_report(run_suite(SUITE, [TargetSpec("reference")], variants))
    assert set(report["pages"]) == {"original"}  # the control never fails


def test_catalog_describes_suites_and_targets() -> None:
    from docstress.catalog import info

    data = info()
    suite = data["suites"][0]
    assert suite["dataset"] == "synthetic"
    assert sum(suite["variants"].values()) == len(generate_variants(SUITE))
    assert suite["variants_by_fact"]["weight"]["value_change"] == 1
    assert suite["source"]["id"] == "arden_hx200"
    targets = {t["name"]: t for t in data["targets"]}
    assert "browser" not in targets["http"]["runs_in"]
    assert targets["reference-blind"]["stages"] == ["answer"]


def test_a_run_can_be_cancelled() -> None:
    plan = plan_run("arden_hx200", ["naive"], ["boundary_shift"], ["clearance"])
    seen: list[int] = []
    with pytest.raises(RunCancelled):
        execute(plan, lambda state: seen.append(state.done), lambda: len(seen) >= 3)
    assert seen[-1] < plan.total


def test_plan_rejects_bad_requests() -> None:
    with pytest.raises(ValueError, match="Unknown facts"):
        plan_run("arden_hx200", ["naive"], facts=["nope"])
    with pytest.raises(ValueError, match="needs the URL"):
        plan_run("arden_hx200", ["http"])
    with pytest.raises(ValueError, match="Unknown suite"):
        plan_run("nope", ["naive"])


@pytest.fixture
def served_naive() -> Iterator[str]:
    server = make_server("naive", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def test_api_checks_and_runs_an_http_target(served_naive: str) -> None:
    client = TestClient(create_app(), base_url=LOCAL)
    checked = client.post("/api/targets/http/check", json={"url": served_naive}).json()
    assert checked["reachable"]
    assert checked["extracted"]
    refused = client.post("/api/targets/http/check", json={"url": "http://u:p@127.0.0.1:1"})
    assert refused.status_code == 422
    assert "credentials" in refused.json()["detail"]
    assert client.post("/api/targets/http/check", json={"url": "ftp://x"}).status_code == 422
    refused = probe_http_target("http://127.0.0.1:9", timeout=1)
    assert not refused["reachable"]
    # A plain explanation, not the raw operating-system error.
    assert "WinError" not in refused["detail"]
    assert "Errno" not in refused["detail"]
    started = client.post(
        "/api/runs",
        json={
            "targets": ["http"],
            "http_url": served_naive,
            "facts": ["weight"],
            "families": ["value_change"],
        },
    )
    assert started.status_code == 202, started.json()
    status = _wait(client, started.json()["id"])
    assert status["status"] == "finished", status
    assert status["tally"]["http"]["tests"] == 2


def test_api_cancels_a_run() -> None:
    client = TestClient(create_app(), base_url=LOCAL)
    started = client.post("/api/runs", json={"targets": ["naive"], "facts": ["clearance"]})
    run_id = started.json()["id"]
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 200
    status = _wait(client, run_id)
    assert status["status"] in {"cancelled", "finished"}
    assert client.post("/api/runs/nope/cancel").status_code == 404


def test_ui_serves_the_page_its_files_and_the_suite_samples(tmp_path: Any) -> None:
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    page = "<!doctype html><title>DocStress</title>"
    (tmp_path / "docstress.html").write_text(page, encoding="utf-8")
    (tmp_path / "docstress-catalog.json").write_text("{}", encoding="utf-8")
    (tmp_path / "docstress-samples").mkdir()
    (tmp_path / "docstress-samples" / "arden_hx200.json").write_text('{"x": 1}', encoding="utf-8")
    (tmp_path.parent / "outside.json").write_text("{}", encoding="utf-8")
    client = TestClient(create_app(tmp_path), base_url=LOCAL)
    assert "DocStress" in client.get("/").text
    assert client.get("/assets/app.js").status_code == 200
    assert client.get("/docstress-catalog.json").status_code == 200
    assert client.get("/docstress-samples/arden_hx200.json").json() == {"x": 1}
    assert client.get("/docstress-samples/missing.json").status_code == 404
    assert client.get("/docstress-samples/..%2F..%2Foutside.json").status_code == 404
    assert client.get("/..%2Foutside.json").status_code == 404


def test_http_target_refuses_unsafe_urls() -> None:
    from docstress.targets.http import HttpTarget

    with pytest.raises(ValueError, match="credentials"):
        HttpTarget("http://user:pass@127.0.0.1:8765")
    with pytest.raises(ValueError, match="http://"):
        HttpTarget("file:///etc/passwd")
    assert HttpTarget("http://127.0.0.1:8765/").url == "http://127.0.0.1:8765"


def test_api_replays_an_http_case_only_with_its_url_confirmed(served_naive: str) -> None:
    variants = [v for v in generate_variants(SUITE) if v.fact == "clearance"]
    spec = TargetSpec("http", {"url": served_naive})
    run = run_suite(SUITE, [spec], variants)
    failing = next(r for r in run.results if not r.diagnosis.passed)
    case = case_from_report(build_report(run), failing.key)
    client = TestClient(create_app(), base_url=LOCAL)
    for route in ("/api/replay", "/api/shrink"):
        refused = client.post(route, json=case)
        assert refused.status_code == 403
        assert served_naive in refused.json()["detail"]
        other = client.post(route, json=case, params={"allow_url": "http://127.0.0.1:1"})
        assert other.status_code == 403
    replayed = client.post("/api/replay", json=case, params={"allow_url": served_naive})
    assert replayed.status_code == 200
    assert replayed.json()["reproduced"]
    # A case whose URL carries credentials is refused, confirmed or not.
    unsafe = {
        **case,
        "target": {
            **case["target"],
            "spec": {"name": "http", "options": {"url": "http://u:p@127.0.0.1:1"}},
        },
    }
    assert (
        client.post(
            "/api/replay", json=unsafe, params={"allow_url": "http://u:p@127.0.0.1:1"}
        ).status_code
        == 422
    )


def test_ui_answers_only_requests_addressed_to_this_computer() -> None:
    app = create_app()
    assert TestClient(app, base_url="http://localhost:8770").get("/api/info").status_code == 200
    rebound = TestClient(app, base_url="http://attacker.example:8770")
    assert rebound.get("/api/info").status_code == 403
    assert rebound.post("/api/runs", json={"suite": "arden_hx200"}).status_code == 403
    local = TestClient(app, base_url=LOCAL)
    response = local.get("/api/info")
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_ui_refuses_posts_from_another_web_site() -> None:
    client = TestClient(create_app(), base_url=LOCAL)
    body = {"url": "http://127.0.0.1:9"}
    other = client.post(
        "/api/targets/http/check", json=body, headers={"Origin": "https://evil.example"}
    )
    assert other.status_code == 403
    null = client.post("/api/targets/http/check", json=body, headers={"Origin": "null"})
    assert null.status_code == 403
    marked = client.post(
        "/api/targets/http/check", json=body, headers={"Sec-Fetch-Site": "cross-site"}
    )
    assert marked.status_code == 403
    same = client.post("/api/targets/http/check", json=body, headers={"Origin": LOCAL})
    assert same.status_code != 403
