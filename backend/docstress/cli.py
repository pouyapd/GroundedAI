"""Command line: ``docstress run``, ``docstress replay``, ``docstress suites``."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from docstress.case import load_case, make_case, replay, save_case
from docstress.edits import FAMILIES, generate_variants
from docstress.model import BUILTIN_SUITES, builtin_suite, load_suite
from docstress.report import build_report, format_summary
from docstress.runner import TargetSpec, run_suite
from docstress.targets import TARGETS


def _suite(name: str):  # type: ignore[no-untyped-def]
    path = Path(name)
    return load_suite(path) if path.suffix == ".json" and path.exists() else builtin_suite(name)


def _run(args: argparse.Namespace) -> int:
    suite = _suite(args.suite)
    families = tuple(args.family) if args.family else FAMILIES
    variants = generate_variants(suite, families=families)
    if args.fact:
        variants = [v for v in variants if v.edits[0].fact in set(args.fact)]
    specs = [TargetSpec(name) for name in args.target]
    run = run_suite(
        suite, specs, variants, progress=None if args.quiet else lambda m: print(m, file=sys.stderr)
    )
    report = build_report(run)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    saved = 0
    for result in run.results:
        if result.diagnosis.passed:
            continue
        spec = next(s for s in specs if s.name == result.target)
        case = make_case(
            suite,
            spec,
            run.targets[spec.name]["describe"],
            result,
            run.documents[result.variant.id],
        )
        safe = result.key.replace("::", "__").replace("/", "_")
        save_case(case, out / "cases" / f"{safe}.json")
        saved += 1
    print(format_summary(report))
    print(f"\nReport: {out / 'report.json'}; {saved} failure cases in {out / 'cases'}")
    return 0


def _replay(args: argparse.Namespace) -> int:
    failed = 0
    for path in args.case:
        result = replay(load_case(path))
        state = "REPRODUCED" if result.reproduced else "NOT REPRODUCED"
        print(f"{state}  {path}")
        for difference in result.differences:
            print(f"  - {difference}")
        failed += not result.reproduced
    return 1 if failed else 0


def _suites(_: argparse.Namespace) -> int:
    for path in sorted(BUILTIN_SUITES.glob("*.json")):
        suite = load_suite(path)
        print(
            f"{suite.id:<20} {len(suite.documents)} documents, {len(suite.questions)} questions"
            f"  {suite.title}"
        )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="docstress",
        description="Metamorphic stress tests for document question answering systems.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="run a suite against one or more targets")
    run.add_argument("--suite", default="arden_hx200", help="built-in suite name or a .json file")
    run.add_argument(
        "--target",
        action="append",
        choices=sorted(TARGETS),
        required=True,
        help="system under test (repeat for several)",
    )
    run.add_argument("--family", action="append", choices=FAMILIES, help="edit families to run")
    run.add_argument("--fact", action="append", help="only edits of this fact (repeatable)")
    run.add_argument("--out", default="docstress-run", help="output folder")
    run.add_argument("--quiet", action="store_true")
    run.set_defaults(handler=_run)

    again = commands.add_parser("replay", help="run saved failure cases again")
    again.add_argument("case", nargs="+", help="case JSON files")
    again.set_defaults(handler=_replay)

    listing = commands.add_parser("suites", help="list the built-in suites")
    listing.set_defaults(handler=_suites)

    args = parser.parse_args(argv)
    code: int = args.handler(args)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
