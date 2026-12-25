"""Write the files the DocStress browser demo opens with, in frontend/public/:

    python scripts/build_docstress_sample.py
    python scripts/build_docstress_sample.py --suite arden_hx200   # one suite only

* ``docstress-samples/<suite>.json``: for every built-in suite, a full run on the reference
  control, the naive baseline and the frozen GroundedAI system, made by the same code as
  ``docstress run``. The page loads the sample of a suite when that suite is first shown, so
  visitors see real results at once and can run tests themselves in the page.
* ``docstress-catalog.json``: the suites, targets and edit families (``docstress.catalog.info``),
  so the page can show them before the Python runtime has started.

All are generated and git-ignored; the runs are deterministic, so running this again gives the
same reports.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from docstress.catalog import info  # noqa: E402
from docstress.edits import generate_variants  # noqa: E402
from docstress.model import BUILTIN_SUITES, builtin_suite  # noqa: E402
from docstress.report import build_report, format_summary  # noqa: E402
from docstress.runner import TargetSpec, run_suite  # noqa: E402

PUBLIC = ROOT / "frontend" / "public"
SAMPLES = PUBLIC / "docstress-samples"
CATALOG = PUBLIC / "docstress-catalog.json"
TARGETS = ("reference", "naive", "grounded")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--suite", action="append", help="only these suites (repeatable)")
    parser.add_argument("--out", type=Path, default=SAMPLES, help="folder for the sample reports")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    names = args.suite or [path.stem for path in sorted(BUILTIN_SUITES.glob("*.json"))]
    args.out.mkdir(parents=True, exist_ok=True)
    total = 0
    for name in names:
        suite = builtin_suite(name)
        run = run_suite(suite, [TargetSpec(t) for t in TARGETS], generate_variants(suite))
        report = build_report(run)
        text = json.dumps(report, separators=(",", ":"), ensure_ascii=False) + "\n"
        (args.out / f"{suite.id}.json").write_text(text, encoding="utf-8", newline="\n")
        size = len(text.encode())
        total += size
        if not args.quiet:
            print(format_summary(report))
        print(f"Wrote {suite.id}.json ({size / 1e6:.1f} MB)")
    catalog = json.dumps(info(), separators=(",", ":"), ensure_ascii=False) + "\n"
    CATALOG.write_text(catalog, encoding="utf-8", newline="\n")
    legacy = PUBLIC / "sample-report.json"  # the single sample of earlier versions
    legacy.unlink(missing_ok=True)
    print(f"{len(names)} samples, {total / 1e6:.1f} MB in {args.out}; catalog {CATALOG}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
