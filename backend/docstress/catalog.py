"""What the UIs offer: suites, targets and edit families (no web framework imported here, so
the in-browser demo can use it too)."""

from __future__ import annotations

from typing import Any

from docstress import __version__
from docstress.edits import FAMILIES
from docstress.model import BUILTIN_SUITES, load_suite

# Targets the UIs offer. "http" needs a URL and is used from the command line.
UI_TARGETS: dict[str, str] = {
    "grounded": "GroundedAI (legacy pipeline, in-process, demo settings)",
    "naive": "Independent baseline: fixed chunks, BM25, best sentence",
    "reference": "Control: answers from the ground truth (must never fail)",
    "reference-blind": "Control: perfect answers, hides every stage",
    "planted-extraction": "Planted bug: loses table rows",
    "planted-retrieval": "Planted bug: misses values after a page break",
    "planted-stale": "Planted bug: answers with the old value",
    "planted-citation": "Planted bug: always cites page 1",
}


def info() -> dict[str, Any]:
    return {
        "version": __version__,
        "families": list(FAMILIES),
        "targets": [{"name": k, "description": v} for k, v in UI_TARGETS.items()],
        "suites": [
            {
                "id": suite.id,
                "title": suite.title,
                "description": suite.description,
                "documents": [d.filename for d in suite.documents],
                "facts": [
                    {"id": f.id, "label": f.label, "value": f.value.text}
                    for f in suite.facts.values()
                ],
                "questions": len(suite.questions),
            }
            for suite in (load_suite(p) for p in sorted(BUILTIN_SUITES.glob("*.json")))
        ],
    }
