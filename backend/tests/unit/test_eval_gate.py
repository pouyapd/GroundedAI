"""scripts/eval_gate.py: limits from a measured report, and the check against them."""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from tests.conftest import REPO_ROOT


def _gate() -> ModuleType:
    script = REPO_ROOT / "scripts" / "eval_gate.py"
    spec = importlib.util.spec_from_file_location("eval_gate_cli", script)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their module up while it loads
    spec.loader.exec_module(module)
    return module


gate = _gate()

SUMMARY: dict[str, Any] = {
    "retrieval": {"recall@5": {"mean": 0.8, "n": 20}},
    "answers": {
        "correct": {"mean": 0.6, "n": 20},
        "false_refusals": 4,
        "invalid_output": 0,
        "errors": 0,
    },
    "abstention": {"recall": 1.0},
    "citations": {"answers_with_invalid_labels": 0},
    "quotes": {"verbatim_share": 1.0, "page_correct_share": 1.0},
    "conflicts": {"reported_by_application": 16},
    "false_conflict_reports": 0,
}


def _limits() -> dict[str, dict[str, Any]]:
    return {limit["metric"]: limit for limit in gate.derive_limits(SUMMARY)}


def _changed(path: str, value: float) -> dict[str, Any]:
    summary = copy.deepcopy(SUMMARY)
    target = summary
    *parents, last = path.split(".")
    for part in parents:
        target = target[part]
    target[last] = value
    return summary


def _failed(summary: dict[str, Any]) -> list[str]:
    results = gate.check("set", summary, gate.derive_limits(SUMMARY))
    return [result.metric for result in results if not result.ok]


def test_safety_metrics_have_no_slack() -> None:
    limits = _limits()
    assert limits["abstention.recall"]["min"] == 1.0
    assert limits["quotes.verbatim_share"]["min"] == 1.0
    assert limits["quotes.page_correct_share"]["min"] == 1.0
    assert limits["citations.answers_with_invalid_labels"]["max"] == 0
    assert limits["false_conflict_reports"]["max"] == 0
    assert limits["answers.errors"]["max"] == 0


def test_quality_metrics_may_lose_one_question() -> None:
    limits = _limits()
    assert limits["answers.correct.mean"]["min"] == pytest.approx(11 / 20)
    assert limits["answers.false_refusals"]["max"] == 5
    assert limits["retrieval.recall@5.mean"]["min"] == pytest.approx(0.75)
    assert limits["conflicts.reported_by_application"]["min"] == 15


def test_the_measured_report_meets_its_own_limits() -> None:
    assert _failed(SUMMARY) == []


def test_one_question_fewer_is_accepted_and_two_are_not() -> None:
    assert _failed(_changed("answers.correct.mean", 0.55)) == []
    assert _failed(_changed("answers.correct.mean", 0.5)) == ["answers.correct.mean"]
    assert _failed(_changed("answers.false_refusals", 6)) == ["answers.false_refusals"]


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("abstention.recall", 0.9),
        ("quotes.verbatim_share", 0.99),
        ("citations.answers_with_invalid_labels", 1),
        ("false_conflict_reports", 1),
    ],
)
def test_any_loss_on_a_safety_metric_fails(path: str, value: float) -> None:
    assert _failed(_changed(path, value)) == [path]


def test_a_missing_metric_fails() -> None:
    summary = copy.deepcopy(SUMMARY)
    del summary["abstention"]
    assert _failed(summary) == ["abstention.recall"]


def test_the_command_checks_existing_reports(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    reports.mkdir()
    tiny = {"dataset": "unused", "offline": True, "limits": gate.derive_limits(SUMMARY)}
    config = {"settings": {"generator": "extractive", "set": {}}, "sets": {"tiny": tiny}}
    config_path = tmp_path / "regression.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    report = reports / "tiny.json"
    report.write_text(json.dumps({"summary": SUMMARY}), encoding="utf-8")
    arguments = ["--no-run", "--gate", str(config_path), "--reports", str(reports)]
    assert gate.main(arguments) == 0
    report.write_text(json.dumps({"summary": _changed("abstention.recall", 0.5)}), encoding="utf-8")
    assert gate.main(arguments) == 1


def test_new_limits_need_a_reason() -> None:
    with pytest.raises(SystemExit):
        gate.main(["--no-run", "--write-limits"])
