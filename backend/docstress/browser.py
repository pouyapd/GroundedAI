"""Entry points for the in-browser demo (Pyodide in a Web Worker): JSON in, JSON out.

The worker calls :func:`patch_for_webassembly` before importing this module, so the GroundedAI
target runs its thread-pool work inline. Everything else is plain Python.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from docstress.case import replay
from docstress.catalog import UI_TARGETS, info
from docstress.edits import FAMILIES, Family, generate_variants
from docstress.model import builtin_suite
from docstress.report import build_report
from docstress.runner import TargetSpec, run_suite


def info_json() -> str:
    return json.dumps(info())


def run_json(request_json: str, progress: Callable[[int, int, str], None] | None = None) -> str:
    request: dict[str, Any] = json.loads(request_json)
    targets = [t for t in request.get("targets", []) if t in UI_TARGETS]
    if not targets:
        raise ValueError("Choose at least one target")
    suite = builtin_suite(str(request.get("suite", "arden_hx200")))
    families: tuple[Family, ...] = tuple(
        f for f in request.get("families") or FAMILIES if f in FAMILIES
    )
    variants = generate_variants(suite, families=families)
    facts = set(request.get("facts") or [])
    if facts:
        variants = [v for v in variants if v.fact in facts]
    total = len(variants) + 1
    done = 0

    def step(message: str) -> None:
        nonlocal done
        done += 1
        if progress is not None:
            progress(done, total, message)

    run = run_suite(suite, [TargetSpec(name) for name in targets], variants, step, facts or None)
    return json.dumps(build_report(run), separators=(",", ":"))


def replay_json(case_json: str) -> str:
    result = replay(json.loads(case_json))
    return json.dumps(
        {
            "reproduced": result.reproduced,
            "documents_identical": result.documents_identical,
            "differences": result.differences,
            "diagnosis": result.diagnosis,
        }
    )


def shrink_json(case_json: str) -> str:
    from docstress.shrink import shrink

    result = shrink(json.loads(case_json))
    return json.dumps(
        {
            "case": result.case,
            "blocks": [result.blocks_before, result.blocks_after],
            "documents": [result.documents_before, result.documents_after],
        }
    )
