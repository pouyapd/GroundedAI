"""Command line: run, replay, shrink, validate, serve, ui, suites."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from docstress.case import load_case, make_case, replay, save_case
from docstress.edits import FAMILIES, generate_variants
from docstress.model import BUILTIN_SUITES, Suite, builtin_suite, load_suite
from docstress.report import build_report, format_summary
from docstress.runner import TargetSpec, run_suite
from docstress.targets import TARGETS


def _suite(name: str) -> Suite:
    path = Path(name)
    return load_suite(path) if path.suffix == ".json" and path.exists() else builtin_suite(name)


def _case_filename(key: str) -> str:
    return key.replace("::", "__").replace("/", "_") + ".json"


def _spec(name: str, args: argparse.Namespace) -> TargetSpec:
    options: dict[str, Any] = {}
    if name == "http":
        if not args.url:
            raise SystemExit("--url is required for the http target")
        options["url"] = args.url
    return TargetSpec(name, options)


def _run(args: argparse.Namespace) -> int:
    suite = _suite(args.suite)
    families = tuple(args.family) if args.family else FAMILIES
    variants = generate_variants(suite, families=families)
    if args.fact:
        variants = [v for v in variants if v.fact in set(args.fact)]
    specs = [_spec(name, args) for name in args.target]
    progress = None if args.quiet else (lambda m: print(m, file=sys.stderr))
    run = run_suite(suite, specs, variants, progress=progress, facts=args.fact or None)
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
        save_case(case, out / "cases" / _case_filename(result.key))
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


def _shrink(args: argparse.Namespace) -> int:
    from docstress.shrink import shrink

    result = shrink(load_case(args.case), max_attempts=args.max_attempts)
    out = Path(args.out) if args.out else Path(args.case).with_suffix(".min.json")
    save_case(result.case, out)
    print(
        f"{result.documents_before} -> {result.documents_after} documents, "
        f"{result.blocks_before} -> {result.blocks_after} blocks "
        f"({result.attempts} attempts). Saved {out}"
    )
    return 0


def _validate(args: argparse.Namespace) -> int:
    from docstress.validate import format_checks, validate

    checks = validate(_suite(args.suite))
    print(format_checks(checks))
    return 0 if all(check.ok for check in checks) else 1


def _serve(args: argparse.Namespace) -> int:
    from docstress.serve import make_server

    server = make_server(args.target, port=args.port)
    print(f"Serving {args.target} on http://127.0.0.1:{args.port} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def _ui(args: argparse.Namespace) -> int:
    import uvicorn

    from docstress.app import create_app

    static = Path(args.static) if args.static else None
    if static is None:
        built = Path(__file__).resolve().parents[2] / "frontend" / "dist-docstress"
        static = built if (built / "docstress.html").exists() else None
    if static is None:
        print("The UI is not built (npm run build:docstress); serving the API only.")
    print(f"DocStress on http://127.0.0.1:{args.port}")
    uvicorn.run(create_app(static), host="127.0.0.1", port=args.port, log_level="warning")
    return 0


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
    run.add_argument("--url", help="base URL for the http target (a test instance)")
    run.add_argument("--family", action="append", choices=FAMILIES, help="edit families to run")
    run.add_argument("--fact", action="append", help="only edits of this fact (repeatable)")
    run.add_argument("--out", default="docstress-run", help="output folder")
    run.add_argument("--quiet", action="store_true")
    run.set_defaults(handler=_run)

    again = commands.add_parser("replay", help="run saved failure cases again")
    again.add_argument("case", nargs="+", help="case JSON files")
    again.set_defaults(handler=_replay)

    small = commands.add_parser("shrink", help="reduce a failure case to a minimal one")
    small.add_argument("case", help="case JSON file")
    small.add_argument("--out", help="output file (default: CASE.min.json)")
    small.add_argument("--max-attempts", type=int, default=300)
    small.set_defaults(handler=_shrink)

    check = commands.add_parser("validate", help="check DocStress against planted bugs")
    check.add_argument("--suite", default="arden_hx200")
    check.set_defaults(handler=_validate)

    serve = commands.add_parser("serve", help="expose a built-in target over HTTP (localhost)")
    serve.add_argument("--target", default="naive", choices=["naive", "grounded"])
    serve.add_argument("--port", type=int, default=8765)
    serve.set_defaults(handler=_serve)

    ui = commands.add_parser("ui", help="open the report explorer and runner (localhost)")
    ui.add_argument("--port", type=int, default=8770)
    ui.add_argument("--static", help="folder of the built UI (default: frontend/dist-docstress)")
    ui.set_defaults(handler=_ui)

    listing = commands.add_parser("suites", help="list the built-in suites")
    listing.set_defaults(handler=_suites)

    args = parser.parse_args(argv)
    code: int = args.handler(args)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
