"""Regression gate: answer quality on the development sets must not fall below recorded limits.

    python scripts/eval_gate.py                    # the sets whose documents are in the repository
    python scripts/eval_gate.py --sets all         # also the sets the fetch scripts download
    python scripts/eval_gate.py --no-run           # check reports written by an earlier run
    python scripts/eval_gate.py --write-limits --reason TEXT   # record new limits (reviewed change)

Each set is run through scripts/rag_eval.py with the settings in evaluation/gates/regression.json
(the application's defaults: extractive generator, hashing embedder, relevance gate v3). Each
report's summary is compared with the set's limits. The exit status is 1 if a limit is broken, a
metric is missing or a set could not be run.

Only development and validation sets are gated. The held-out test sets are run once per release
with settings fixed in advance (docs/EVALUATION.md), never in a loop that could tune to them.

Limits follow one rule (``derive_limits``). Safety metrics have no slack: abstention recall,
verbatim and page-correct quotes, invalid citation labels, false conflict reports, errors.
Quality metrics may lose at most one question: answers correct, false refusals, recall@5 and
conflicts reported. The pipeline is deterministic; the one question absorbs platform differences
in PDF text extraction, not noise.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
GATE_FILE = REPO_ROOT / "evaluation" / "gates" / "regression.json"
DEFAULT_REPORTS = REPO_ROOT / "evaluation" / "reports" / "local" / "gate"

STRICT_MIN = ("abstention.recall", "quotes.verbatim_share", "quotes.page_correct_share")
STRICT_MAX = (
    "citations.answers_with_invalid_labels",
    "false_conflict_reports",
    "answers.errors",
    "answers.invalid_output",
)


@dataclass(frozen=True)
class Result:
    dataset: str
    metric: str
    value: float | None
    limit: str
    ok: bool


def metric(summary: dict[str, Any], path: str) -> float | None:
    """The number at a dotted path of a report summary, or None if it is absent."""
    value: Any = summary
    for part in path.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def _floor4(value: float) -> float:
    return math.floor(value * 10_000 + 1e-6) / 10_000


def derive_limits(summary: dict[str, Any]) -> list[dict[str, Any]]:
    """Limits for one set from a report of the accepted code (the rule in the module docstring)."""
    limits: list[dict[str, Any]] = []
    for path in STRICT_MIN:
        value = metric(summary, path)
        if value is not None:
            limits.append({"metric": path, "min": value, "measured": value})
    for path in STRICT_MAX:
        value = metric(summary, path)
        if value is not None:
            limits.append({"metric": path, "max": value, "measured": value})
    correct = metric(summary, "answers.correct.mean")
    answered = metric(summary, "answers.correct.n")
    if correct is not None and answered:
        hits = round(correct * answered)
        limits.append(
            {
                "metric": "answers.correct.mean",
                "min": _floor4(max(hits - 1, 0) / answered),
                "measured": correct,
            }
        )
    refusals = metric(summary, "answers.false_refusals")
    if refusals is not None:
        limits.append(
            {"metric": "answers.false_refusals", "max": refusals + 1, "measured": refusals}
        )
    recall = metric(summary, "retrieval.recall@5.mean")
    scored = metric(summary, "retrieval.recall@5.n")
    if recall is not None and scored:
        limits.append(
            {
                "metric": "retrieval.recall@5.mean",
                "min": _floor4(max(recall - 1 / scored, 0.0)),
                "measured": recall,
            }
        )
    conflicts = metric(summary, "conflicts.reported_by_application")
    if conflicts:
        limits.append(
            {
                "metric": "conflicts.reported_by_application",
                "min": conflicts - 1,
                "measured": conflicts,
            }
        )
    return limits


def check(dataset: str, summary: dict[str, Any], limits: list[dict[str, Any]]) -> list[Result]:
    """Compares a summary with its limits; a missing metric fails."""
    results: list[Result] = []
    for limit in limits:
        value = metric(summary, limit["metric"])
        if "min" in limit:
            text = f">= {limit['min']}"
            ok = value is not None and value >= limit["min"] - 1e-9
        else:
            text = f"<= {limit['max']}"
            ok = value is not None and value <= limit["max"] + 1e-9
        results.append(Result(dataset, limit["metric"], value, text, ok))
    return results


def run_set(name: str, spec: dict[str, Any], settings: dict[str, Any], out: Path) -> str | None:
    """Runs one set through scripts/rag_eval.py; returns an error message or None."""
    command = [
        sys.executable,
        str(REPO_ROOT / "scripts" / "rag_eval.py"),
        "--dataset", str(REPO_ROOT / spec["dataset"]),
        "--generator", settings["generator"],
        "--label", f"regression gate: {name}",
        "--out", str(out),
    ]  # fmt: skip
    for key, value in settings.get("set", {}).items():
        command += ["--set", f"{key}={value}"]
    done = subprocess.run(  # noqa: S603 - this interpreter and a script of this repository
        command, cwd=REPO_ROOT, capture_output=True, text=True, check=False
    )
    if done.returncode != 0:
        tail = "\n".join((done.stdout + done.stderr).strip().splitlines()[-15:])
        return f"rag_eval.py exited with {done.returncode}:\n{tail}"
    return None


def _selected(gate: dict[str, Any], which: str) -> dict[str, dict[str, Any]]:
    sets: dict[str, dict[str, Any]] = gate["sets"]
    return {name: spec for name, spec in sets.items() if which == "all" or spec.get("offline")}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--sets", choices=["offline", "all"], default="offline")
    parser.add_argument("--reports", type=Path, default=DEFAULT_REPORTS)
    parser.add_argument("--gate", type=Path, default=GATE_FILE)
    parser.add_argument("--no-run", action="store_true", help="check existing reports only")
    parser.add_argument("--write-limits", action="store_true")
    parser.add_argument("--reason", default="")
    args = parser.parse_args(argv)
    if args.write_limits and not args.reason.strip():
        parser.error("--write-limits needs --reason: new limits are a reviewed change")

    gate = json.loads(args.gate.read_text(encoding="utf-8"))
    # A pre-registered gate (it has a "frozen" field) keeps the limits it was committed with,
    # and runs only after its settings were frozen in a commit of their own.
    if "frozen" in gate and args.write_limits:
        parser.error("this gate is pre-registered: its limits are fixed and never rewritten")
    if gate.get("frozen") is False and not args.no_run:
        parser.error("this gate's settings are not frozen yet: freeze them in a commit first")
    args.reports.mkdir(parents=True, exist_ok=True)
    failures: list[str] = []
    results: list[Result] = []
    for name, spec in _selected(gate, args.sets).items():
        report_path = args.reports / f"{name}.json"
        if not args.no_run:
            print(f"running {name} ...", flush=True)
            error = run_set(name, spec, gate["settings"], report_path)
            if error:
                failures.append(f"{name}: {error}")
                continue
        if not report_path.exists():
            failures.append(f"{name}: no report at {report_path}")
            continue
        report = json.loads(report_path.read_text(encoding="utf-8"))
        summary = report["summary"]
        if args.write_limits:
            spec["limits"] = derive_limits(summary)
            spec["measured"] = {
                "commit": report.get("code", {}).get("commit"),
                "uncommitted_changes": report.get("code", {}).get("uncommitted_changes"),
                "date": datetime.now(UTC).strftime("%Y-%m-%d"),
                "reason": args.reason.strip(),
            }
            continue
        if not spec.get("limits"):
            failures.append(f"{name}: no limits recorded (run with --write-limits)")
            continue
        results += check(name, summary, spec["limits"])

    if args.write_limits:
        args.gate.write_text(json.dumps(gate, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(f"limits written to {args.gate}")
        return 1 if failures else 0

    width = max((len(r.metric) for r in results), default=10)
    for result in results:
        shown = "missing" if result.value is None else f"{result.value:g}"
        status = "PASS" if result.ok else "FAIL"
        name = f"{result.dataset:<24} {result.metric:<{width}}"
        print(f"{status}  {name}  {shown:>8}  ({result.limit})")
    broken = [r for r in results if not r.ok]
    for failure in failures:
        print(f"ERROR {failure}")
    print(f"{len(results) - len(broken)} of {len(results)} limits met; {len(failures)} set errors")
    return 1 if broken or failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
