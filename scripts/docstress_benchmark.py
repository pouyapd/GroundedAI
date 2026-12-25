"""Run every built-in DocStress suite against the built-in targets and summarise the results.

    python scripts/docstress_benchmark.py --out docstress-benchmark
    python scripts/docstress_benchmark.py --check docs/docstress/benchmark.json

Writes ``report-<suite>.json`` for each suite (the same report as ``docstress run``) and
``benchmark.json`` with the numbers quoted in docs/docstress/BENCHMARK.md. The run is
deterministic: the same code gives the same numbers. ``--check`` compares a new run with a saved
summary and exits 1 if any number differs.

Besides the systems, it runs the controls and the planted-bug targets (``docstress validate``),
so the summary also records whether DocStress itself behaved as designed on every suite.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from docstress import __version__  # noqa: E402
from docstress.edits import generate_variants  # noqa: E402
from docstress.model import BUILTIN_SUITES, load_suite  # noqa: E402
from docstress.report import build_report  # noqa: E402
from docstress.runner import TargetSpec, run_suite  # noqa: E402
from docstress.stats import mcnemar_exact, wilson  # noqa: E402
from docstress.validate import validate  # noqa: E402

SYSTEMS = ("naive", "grounded")
BOOTSTRAP_ROUNDS = 2000
BOOTSTRAP_SEED = 20261223
CONTROLS = ("reference", "reference-blind")
STAGES = ("extraction", "retrieval", "answer", "citation")


def _rate(k: int, n: int) -> dict[str, Any]:
    interval = wilson(k, n)
    return {
        "k": k,
        "n": n,
        "rate": round(k / n, 4) if n else None,
        "ci95": [round(v, 4) for v in interval] if interval else None,
    }


def summarise_suite(report: dict[str, Any]) -> dict[str, Any]:
    targets = {}
    for name, data in report["targets"].items():
        overall = data["overall"]
        original = data["by_family"]["original"]["pass"]
        targets[name] = {
            "tests": overall["tests"],
            "failures": overall["failures"],
            "pass": _rate(overall["pass"]["k"], overall["pass"]["n"]),
            "flip": _rate(overall["flip"]["k"], overall["flip"]["n"]),
            "original_pass": _rate(original["k"], original["n"]),
            "failed_stage": overall["failed_stage"],
            "upstream_unobservable": overall["upstream_unobservable"],
            "by_family": {
                family: {"pass": _rate(s["pass"]["k"], s["pass"]["n"]), "flips": s["flip"]["k"]}
                for family, s in data["by_family"].items()
            },
        }
    comparisons = [
        {k: c[k] for k in ("a", "b", "paired_tests", "only_a_passed", "only_b_passed")}
        | {"mcnemar_p": float(f"{c['mcnemar_p']:.3g}")}
        for c in report["comparisons"]
        if {c["a"], c["b"]} == set(SYSTEMS)
    ]
    return {
        "suite": report["suite"]["id"],
        "title": report["suite"]["title"],
        "facts": len(report["suite"]["facts"]),
        "variants": len(report["variants"]),
        "targets": targets,
        "comparisons": comparisons,
    }


def pooled(suites: list[dict[str, Any]], reports: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name in (*SYSTEMS, *CONTROLS):
        rows = [s["targets"][name] for s in suites if name in s["targets"]]
        tests = sum(r["tests"] for r in rows)
        failures = sum(r["failures"] for r in rows)
        flips = sum(r["flip"]["k"] for r in rows)
        eligible = sum(r["flip"]["n"] for r in rows)
        out[name] = {
            "tests": tests,
            "pass": _rate(tests - failures, tests),
            "flip": _rate(flips, eligible),
            "failed_stage": {s: sum(r["failed_stage"][s] for r in rows) for s in STAGES},
        }
    only_a = only_b = paired = 0
    for report in reports:
        outcome: dict[str, dict[tuple[str, str], bool]] = {name: {} for name in SYSTEMS}
        for r in report["results"]:
            if r["target"] in outcome:
                outcome[r["target"]][(r["variant"], r["question"])] = r["passed"]
        a, b = (outcome[name] for name in SYSTEMS)
        shared = set(a) & set(b)
        paired += len(shared)
        only_a += sum(a[k] and not b[k] for k in shared)
        only_b += sum(b[k] and not a[k] for k in shared)
    out["fact_clustered"] = cluster_bootstrap(reports)
    out["comparison"] = {
        "a": SYSTEMS[0],
        "b": SYSTEMS[1],
        "paired_tests": paired,
        "only_a_passed": only_a,
        "only_b_passed": only_b,
        "mcnemar_p": float(f"{mcnemar_exact(only_a, only_b):.3g}"),
    }
    return out


def cluster_bootstrap(reports: list[dict[str, Any]]) -> dict[str, Any]:
    """95% intervals that resample whole facts instead of single tests.

    The roughly twelve tests of one fact share its sentence, page and wording, so they are not
    independent; a Wilson interval over all tests is too narrow. Here the facts (across all
    suites) are drawn with replacement and every test of a drawn fact comes along.
    """
    clusters: dict[tuple[str, str], dict[str, list[bool]]] = {}
    paired: dict[tuple[str, str], list[int]] = {}
    for report in reports:
        tests: dict[tuple[str, str], tuple[tuple[str, str], dict[str, bool]]] = {}
        for r in report["results"]:
            if r["target"] not in SYSTEMS:
                continue
            fact = (report["suite"]["id"], r["fact"])
            passed = r["passed"]
            clusters.setdefault(fact, {name: [] for name in SYSTEMS})[r["target"]].append(passed)
            tests.setdefault((r["variant"], r["question"]), (fact, {}))[1][r["target"]] = passed
        for fact, outcome in tests.values():
            if all(name in outcome for name in SYSTEMS):
                paired.setdefault(fact, []).append(
                    int(outcome[SYSTEMS[1]]) - int(outcome[SYSTEMS[0]])
                )
    facts = sorted(clusters)
    rng = random.Random(BOOTSTRAP_SEED)  # noqa: S311 - a fixed seed keeps the intervals reproducible
    rates: dict[str, list[float]] = {name: [] for name in SYSTEMS}
    differences: list[float] = []
    for _ in range(BOOTSTRAP_ROUNDS):
        drawn = [facts[rng.randrange(len(facts))] for _ in facts]
        for name in SYSTEMS:
            outcomes = [o for fact in drawn for o in clusters[fact][name]]
            rates[name].append(sum(outcomes) / len(outcomes))
        diffs = [d for fact in drawn for d in paired.get(fact, [])]
        differences.append(sum(diffs) / len(diffs))

    def interval(values: list[float]) -> list[float]:
        ordered = sorted(values)
        return [
            round(ordered[int(0.025 * len(ordered))], 4),
            round(ordered[int(0.975 * len(ordered)) - 1], 4),
        ]

    return {
        "facts": len(facts),
        "rounds": BOOTSTRAP_ROUNDS,
        "seed": BOOTSTRAP_SEED,
        "pass_ci95": {name: interval(rates[name]) for name in SYSTEMS},
        "difference": f"{SYSTEMS[1]} minus {SYSTEMS[0]}, pass rate on paired tests",
        "difference_ci95": interval(differences),
    }


def run(out: Path | None) -> dict[str, Any]:
    suites: list[dict[str, Any]] = []
    reports: list[dict[str, Any]] = []
    plants: dict[str, Any] = {}
    started = time.perf_counter()
    for path in sorted(BUILTIN_SUITES.glob("*.json")):
        suite = load_suite(path)
        variants = generate_variants(suite)
        specs = [TargetSpec(name) for name in (*CONTROLS, *SYSTEMS)]
        report = build_report(run_suite(suite, specs, variants))
        reports.append(report)
        suites.append(summarise_suite(report))
        checks = validate(suite, variants)
        plants[suite.id] = {
            c.target: {"stage": c.stage, "planted": c.predicted, "found": c.detected, "ok": c.ok}
            for c in checks
        }
        if out:
            out.mkdir(parents=True, exist_ok=True)
            text = json.dumps(report, separators=(",", ":"), ensure_ascii=False) + "\n"
            (out / f"report-{suite.id}.json").write_text(text, encoding="utf-8", newline="\n")
        print(f"{suite.id}: done", file=sys.stderr)
    summary = {
        "docstress": __version__,
        "suites": suites,
        "pooled": pooled(suites, reports),
        "planted_bug_checks": plants,
    }
    print(f"{time.perf_counter() - started:.0f} s", file=sys.stderr)
    return summary


def _differences(old: Any, new: Any, where: str = "") -> list[tuple[str, Any, Any]]:
    """The paths at which two JSON values differ."""
    if isinstance(old, dict) and isinstance(new, dict):
        found: list[tuple[str, Any, Any]] = []
        for key in sorted(set(old) | set(new), key=str):
            found += _differences(old.get(key), new.get(key), f"{where}.{key}")
        return found
    if isinstance(old, list) and isinstance(new, list) and len(old) == len(new):
        found = []
        for i, (a, b) in enumerate(zip(old, new, strict=True)):
            found += _differences(a, b, f"{where}[{i}]")
        return found
    return [] if old == new else [(where or ".", old, new)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, help="folder for the reports and benchmark.json")
    parser.add_argument("--check", type=Path, help="a saved benchmark.json to compare with")
    args = parser.parse_args()
    summary = run(args.out)
    text = json.dumps(summary, indent=1, ensure_ascii=False) + "\n"
    if args.out:
        (args.out / "benchmark.json").write_text(text, encoding="utf-8", newline="\n")
    if args.check:
        saved = json.loads(args.check.read_text(encoding="utf-8"))
        saved.pop("docstress", None)
        fresh = json.loads(text)
        fresh.pop("docstress", None)
        if saved != fresh:
            print("The results differ from the saved summary:", file=sys.stderr)
            for where, old, new in _differences(saved, fresh)[:20]:
                print(f"  {where}: saved {old!r}, now {new!r}", file=sys.stderr)
            return 1
        print("Same results as the saved summary.", file=sys.stderr)
    if not args.out and not args.check:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
