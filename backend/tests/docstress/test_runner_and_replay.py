"""End to end: controls, the independent baseline, saved cases and their replay."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from docstress.case import load_case, make_case, replay, save_case
from docstress.cli import main
from docstress.edits import generate_variants
from docstress.model import builtin_suite
from docstress.report import build_report
from docstress.runner import Outcome, RunResult, TargetSpec, run_suite

SUITE = builtin_suite("arden_hx200")


@pytest.fixture(scope="module")
def run() -> RunResult:
    specs = [TargetSpec("reference"), TargetSpec("reference-blind"), TargetSpec("naive")]
    return run_suite(SUITE, specs)


def _results(run: RunResult, target: str) -> list[Outcome]:
    return [r for r in run.results if r.target == target]


def test_the_perfect_control_never_fails(run: RunResult) -> None:
    results = _results(run, "reference")
    assert len(results) == len(SUITE.questions) + len(generate_variants(SUITE))
    assert all(r.diagnosis.passed for r in results)


def test_the_blind_control_passes_with_hidden_stages_unobservable(run: RunResult) -> None:
    for result in _results(run, "reference-blind"):
        assert result.diagnosis.passed
        assert result.diagnosis.status("extraction") == "unobservable"
        assert result.diagnosis.status("retrieval") == "unobservable"
        assert result.diagnosis.status("citation") == "unobservable"


def test_the_baseline_cites_the_first_page_of_a_split_chunk(run: RunResult) -> None:
    (result,) = [
        r
        for r in _results(run, "naive")
        if r.variant.id == "boundary_shift/clearance/page_split_before_value"
    ]
    assert result.baseline_passed
    assert result.flipped
    assert result.diagnosis.answer.verdict == "correct"
    assert result.diagnosis.failed_stage == "citation"


def test_report_counts_and_comparisons(run: RunResult) -> None:
    report = build_report(run)
    assert report["targets"]["reference"]["overall"]["failures"] == 0
    naive = report["targets"]["naive"]["overall"]
    assert naive["failures"] == sum(not r.diagnosis.passed for r in _results(run, "naive"))
    assert sum(naive["failed_stage"].values()) == naive["failures"]
    low, high = naive["pass"]["ci95"]
    assert 0 <= low <= naive["pass"]["rate"] <= high <= 1
    assert {(c["a"], c["b"]) for c in report["comparisons"]} == {
        ("reference", "reference-blind"),
        ("reference", "naive"),
        ("reference-blind", "naive"),
    }
    json.dumps(report)  # plain JSON


def test_saved_failures_replay_identically(run: RunResult, tmp_path: Path) -> None:
    failures = [r for r in _results(run, "naive") if not r.diagnosis.passed]
    assert failures
    spec = TargetSpec("naive")
    describe = run.targets["naive"]["describe"]
    for result in failures:
        path = save_case(
            make_case(SUITE, spec, describe, result, run.documents[result.variant.id]),
            tmp_path / f"{len(list(tmp_path.iterdir()))}.json",
        )
        outcome = replay(load_case(path))
        assert outcome.reproduced, (result.key, outcome.differences)
        assert outcome.documents_identical


def test_a_tampered_case_is_not_reproduced(run: RunResult, tmp_path: Path) -> None:
    result = next(r for r in _results(run, "naive") if not r.diagnosis.passed)
    case = make_case(SUITE, TargetSpec("naive"), {}, result, run.documents[result.variant.id])
    case["documents"] = {name: "0" * 64 for name in case["documents"]}
    case["diagnosis"]["failed_stage"] = "extraction"
    outcome = replay(case)
    assert not outcome.reproduced
    assert not outcome.documents_identical
    assert any("failed_stage" in d for d in outcome.differences)


def test_cli_run_and_replay(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "run"
    code = main(["run", "--target", "naive", "--fact", "clearance", "--out", str(out), "--quiet"])
    assert code == 0
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert report["format"] == "docstress-report/1"
    cases = sorted((out / "cases").glob("*.json"))
    assert cases
    assert main(["replay", *map(str, cases)]) == 0
    assert "REPRODUCED" in capsys.readouterr().out


def test_a_fact_filter_also_limits_the_original_questions() -> None:
    variants = generate_variants(SUITE, families=("value_change",))
    run = run_suite(SUITE, [TargetSpec("reference")], variants, facts={"voltage"})
    assert [v.id for v in run.variants] == ["original", "value_change/voltage"]
    assert {r.question.fact for r in run.results} == {"voltage"}
    assert all(r.baseline_passed is not None for r in run.results)
