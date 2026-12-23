"""Write the report the DocStress browser demo opens with (frontend/public/sample-report.json).

    python scripts/build_docstress_sample.py

It is a full run of the built-in suite on the reference target, the naive baseline and the frozen
GroundedAI system, made by the same code as ``docstress run``. Visitors see real results at once
and can run tests themselves in the page. The file is generated and git-ignored; the run is
deterministic, so running this again gives the same report.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from docstress.edits import generate_variants  # noqa: E402
from docstress.model import builtin_suite  # noqa: E402
from docstress.report import build_report, format_summary  # noqa: E402
from docstress.runner import TargetSpec, run_suite  # noqa: E402

OUT = ROOT / "frontend" / "public" / "sample-report.json"
TARGETS = ("reference", "naive", "grounded")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--suite", default="arden_hx200")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    suite = builtin_suite(args.suite)
    run = run_suite(suite, [TargetSpec(name) for name in TARGETS], generate_variants(suite))
    report = build_report(run)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(report, separators=(",", ":"), ensure_ascii=False) + "\n"
    args.out.write_text(text, encoding="utf-8", newline="\n")
    print(format_summary(report))
    print(f"\nWrote {args.out} ({len(text.encode()) / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
