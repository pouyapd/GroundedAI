"""Shrink a failure case to the smallest documents that still fail the same way.

Greedy delta debugging over the suite's content: first whole documents, then blocks (headings,
paragraphs, tables) of the remaining documents, in halves and then one by one. A removal is
kept when the target, asked the same question about the re-rendered documents, still fails at
the same stage with the same verdict. The fact's own block is never removed, so the edit still
applies and the expected answer is unchanged.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from docstress.case import CASE_FORMAT, make_case
from docstress.edits import EditError, Variant, prepare
from docstress.model import Suite
from docstress.runner import Outcome, TargetSpec, run_prepared

Signature = tuple[str | None, str]


@dataclass(slots=True)
class ShrinkResult:
    case: dict[str, Any]
    blocks_before: int
    blocks_after: int
    documents_before: int
    documents_after: int
    attempts: int


def _restrict(suite: Suite, keep: dict[str, list[int]]) -> Suite:
    """Keep only the listed blocks of the listed documents; drop facts no longer placed."""
    documents = [
        replace(document, blocks=tuple(document.blocks[i] for i in keep[document.id]))
        for document in suite.documents
        if keep.get(document.id)
    ]
    reduced = suite.with_documents(documents)
    placed = {f for d in reduced.documents for b in d.blocks for f in b.placeholders()}
    facts = {k: v for k, v in suite.facts.items() if k in placed}
    questions = tuple(q for q in suite.questions if q.fact in placed)
    return replace(reduced, facts=facts, questions=questions)


def _signature(result: Outcome) -> Signature:
    return result.diagnosis.failed_stage, result.diagnosis.answer.verdict


def shrink(
    case: dict[str, Any],
    max_attempts: int = 300,
    progress: Callable[[str], None] | None = None,
) -> ShrinkResult:
    if case.get("format") != CASE_FORMAT:
        raise ValueError("Not a DocStress case")
    suite = Suite.from_dict(case["suite"])
    variant = Variant.from_dict(case["variant"])
    question_id = case["question"]["id"]
    fact_id = suite.question(question_id).fact
    spec = TargetSpec.from_dict(case["target"]["spec"])
    wanted: Signature = (case["diagnosis"]["failed_stage"], case["diagnosis"]["verdict"])
    if wanted[0] is None:
        raise ValueError("The case passed; there is nothing to shrink")
    home, fact_block, _ = suite.placement(fact_id)
    home_id = suite.documents[home].id

    keep = {d.id: list(range(len(d.blocks))) for d in suite.documents}
    attempts = 0
    last: Outcome | None = None

    def fails_the_same(candidate: dict[str, list[int]]) -> Outcome | None:
        nonlocal attempts
        attempts += 1
        try:
            prepared = prepare(_restrict(suite, candidate), variant).only(question_id)
        except (EditError, KeyError, ValueError):
            return None
        (result,) = run_prepared(prepared, spec.build, spec.name)
        return result if _signature(result) == wanted else None

    # 1. whole documents
    for document in suite.documents:
        if document.id == home_id or attempts >= max_attempts:
            continue
        candidate = {k: v for k, v in keep.items() if k != document.id}
        if (result := fails_the_same(candidate)) is not None:
            keep, last = candidate, result
            if progress:
                progress(f"removed document {document.filename}")

    # 2. blocks: chunks of half the document, then a quarter, ... then single blocks
    for document_id in list(keep):
        protected = fact_block if document_id == home_id else None
        size = len(keep[document_id]) // 2
        while attempts < max_attempts:
            size = max(1, size)
            start = 0
            while start < len(keep[document_id]) and attempts < max_attempts:
                current = keep[document_id]
                chunk = [i for i in current[start : start + size] if i != protected]
                candidate = dict(keep)
                candidate[document_id] = [i for i in current if i not in chunk]
                if chunk and (result := fails_the_same(candidate)) is not None:
                    keep, last = candidate, result
                else:
                    start += size
            if size == 1:
                break
            size //= 2

    reduced = _restrict(suite, keep)
    if last is None:  # nothing could be removed: replay the original once for a fresh record
        last = fails_the_same(keep)
        if last is None:
            raise RuntimeError("The case no longer fails the same way; replay it first")
    prepared = prepare(reduced, variant)
    documents = {d.filename: d.sha256 for d in prepared.rendered.documents}
    shrunk = make_case(reduced, spec, case["target"].get("describe", {}), last, documents)
    blocks_before = sum(len(d.blocks) for d in suite.documents)
    blocks_after = sum(len(d.blocks) for d in reduced.documents)
    shrunk["shrunk_from"] = {
        "id": case.get("id"),
        "documents": len(suite.documents),
        "blocks": blocks_before,
    }
    return ShrinkResult(
        shrunk,
        blocks_before,
        blocks_after,
        len(suite.documents),
        len(reduced.documents),
        attempts,
    )
