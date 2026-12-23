"""Entry points for the in-browser demo (Pyodide in a Web Worker): JSON in, JSON out.

The worker calls :func:`patch_for_webassembly` before importing this module, so the GroundedAI
target runs its thread-pool work inline. Everything else is plain Python.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from docstress.case import replay
from docstress.catalog import info
from docstress.execution import Progress, execute, plan_run


def info_json() -> str:
    return json.dumps(info())


def run_json(request_json: str, progress: Callable[[str], None] | None = None) -> str:
    """Run a suite; ``progress`` receives a JSON object (done, total, last, tally per target)."""
    request: dict[str, Any] = json.loads(request_json)
    targets = [str(t) for t in request.get("targets", [])]
    if "http" in targets:
        raise ValueError(
            "The HTTP target cannot run in the browser demo; use `docstress ui` or the command line"
        )
    plan = plan_run(
        str(request.get("suite", "arden_hx200")),
        targets,
        request.get("families") or None,
        request.get("facts") or None,
    )

    def report_progress(state: Progress) -> None:
        if progress is not None:
            progress(json.dumps(state.to_dict()))

    return json.dumps(execute(plan, report_progress), separators=(",", ":"))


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
