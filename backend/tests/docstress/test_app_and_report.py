"""The local web API and the report's case assembly."""

from __future__ import annotations

import time

from fastapi.testclient import TestClient

from docstress.app import create_app
from docstress.case import make_case, replay
from docstress.edits import generate_variants
from docstress.model import builtin_suite
from docstress.report import build_report, case_from_report
from docstress.runner import TargetSpec, run_suite

SUITE = builtin_suite("arden_hx200")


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
    client = TestClient(create_app())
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
    client = TestClient(create_app())
    assert client.post("/api/runs", json={"targets": ["http"]}).status_code == 422
    assert client.post("/api/runs", json={"targets": ["nope"]}).status_code == 422
    assert client.post("/api/replay", json={"format": "x"}).status_code == 422


def test_browser_entry_points_round_trip_json() -> None:
    import json

    from docstress.browser import info_json, replay_json, run_json

    assert json.loads(info_json())["suites"]
    seen: list[tuple[int, int]] = []
    report = json.loads(
        run_json(
            json.dumps(
                {"targets": ["naive"], "facts": ["clearance"], "families": ["boundary_shift"]}
            ),
            lambda done, total, _: seen.append((done, total)),
        )
    )
    assert seen[-1][0] == seen[-1][1]
    failing = next(r for r in report["results"] if not r["passed"])
    replayed = json.loads(replay_json(json.dumps(case_from_report(report, failing["key"]))))
    assert replayed["reproduced"]
