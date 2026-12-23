"""What the UIs offer: suites, targets and edit families (no web framework imported here, so
the in-browser demo can use it too)."""

from __future__ import annotations

from collections import Counter
from typing import Any

from docstress import __version__
from docstress.edits import FAMILIES, generate_variants
from docstress.model import BUILTIN_SUITES, Suite, load_suite

# Targets the UIs offer for a run. "http" also needs a URL (see TARGET_INFO).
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

ALL_STAGES = ["extraction", "retrieval", "answer", "citation"]

# kind: system (a real pipeline), baseline, control, planted (validation), external.
# runs_in: where the target can execute ("local" = `docstress ui`, "browser" = Pyodide demo).
TARGET_INFO: dict[str, dict[str, Any]] = {
    "grounded": {
        "label": "GroundedAI (legacy)",
        "kind": "system",
        "stages": ALL_STAGES,
        "runs_in": ["cli", "local", "browser"],
        "detail": (
            "The frozen GroundedAI pipeline from this repository, run in-process with the "
            "settings of its public demo: pypdf extraction, SQLite full-text search, extractive "
            "answers with page citations and a conflict check between sources."
        ),
    },
    "naive": {
        "label": "Naive baseline",
        "kind": "baseline",
        "stages": ALL_STAGES,
        "runs_in": ["cli", "local", "browser"],
        "detail": (
            "An independent, deliberately simple pipeline: pypdf extraction, 500-character "
            "chunks, BM25 ranking (top 3) and the best-matching sentence as the answer."
        ),
    },
    "reference": {
        "label": "Reference control",
        "kind": "control",
        "stages": ALL_STAGES,
        "runs_in": ["cli", "local", "browser"],
        "detail": "Answers from the ground truth. It must never fail; if it does, a test is wrong.",
    },
    "reference-blind": {
        "label": "Blind reference control",
        "kind": "control",
        "stages": ["answer"],
        "runs_in": ["cli", "local", "browser"],
        "detail": (
            "The same perfect answers, but it exposes only the answer, so the other stages "
            "are reported as not exposed."
        ),
    },
    "planted-extraction": {
        "label": "Planted: extraction",
        "kind": "planted",
        "stages": ALL_STAGES,
        "runs_in": ["cli", "local", "browser"],
        "detail": "The naive baseline with a planted bug: table rows are lost during extraction.",
    },
    "planted-retrieval": {
        "label": "Planted: retrieval",
        "kind": "planted",
        "stages": ALL_STAGES,
        "runs_in": ["cli", "local", "browser"],
        "detail": (
            "Planted bug: when a value follows a page break, only the first fragment is retrieved."
        ),
    },
    "planted-stale": {
        "label": "Planted: stale answer",
        "kind": "planted",
        "stages": ALL_STAGES,
        "runs_in": ["cli", "local", "browser"],
        "detail": "Planted bug: answers with the outdated value whenever one exists.",
    },
    "planted-citation": {
        "label": "Planted: citation",
        "kind": "planted",
        "stages": ALL_STAGES,
        "runs_in": ["cli", "local", "browser"],
        "detail": "Planted bug: always cites page 1.",
    },
    "http": {
        "label": "External HTTP system",
        "kind": "external",
        "stages": ALL_STAGES,
        "runs_in": ["cli", "local"],
        "detail": (
            "Your own system behind four JSON endpoints (reset, documents, ask, optional "
            "extracted). Stages it does not return are reported as not exposed."
        ),
    },
}

# Every built-in suite is written for DocStress: fictional documents, no real data.
DATASET_TYPE = "synthetic"


def _suite_info(suite: Suite) -> dict[str, Any]:
    variants = generate_variants(suite)
    by_fact: dict[str, Counter[str]] = {fact: Counter() for fact in suite.facts}
    for variant in variants:
        if variant.fact is not None:
            by_fact[variant.fact][variant.family] += 1
    return {
        "id": suite.id,
        "title": suite.title,
        "description": suite.description,
        "dataset": DATASET_TYPE,
        "documents": [d.filename for d in suite.documents],
        "facts": [
            {"id": f.id, "label": f.label, "value": f.value.text, "document": f.document}
            for f in suite.facts.values()
        ],
        "questions": len(suite.questions),
        "variants": dict(Counter(v.family for v in variants)),
        "variants_by_fact": {fact: dict(counts) for fact, counts in by_fact.items()},
        "source": suite.to_dict(),
    }


def info() -> dict[str, Any]:
    return {
        "version": __version__,
        "families": list(FAMILIES),
        "targets": [
            {"name": name, "description": UI_TARGETS.get(name, ""), **TARGET_INFO[name]}
            for name in TARGET_INFO
        ],
        "suites": [_suite_info(load_suite(p)) for p in sorted(BUILTIN_SUITES.glob("*.json"))],
    }
