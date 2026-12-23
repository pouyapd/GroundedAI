"""The legacy GroundedAI pipeline as a target: in-process, every stage exposed."""

from __future__ import annotations

from docstress.edits import ORIGINAL, Edit, Variant, prepare
from docstress.model import builtin_suite
from docstress.runner import TargetSpec, run_prepared

SUITE = builtin_suite("arden_hx200")


def _run(variant: Variant) -> dict[str, object]:
    spec = TargetSpec("grounded")
    results = run_prepared(prepare(SUITE, variant), spec.build, spec.name)
    return {r.question.id: r for r in results}


def test_grounded_exposes_every_stage_and_answers_prose_facts() -> None:
    results = _run(ORIGINAL)
    result = results["q_max_pressure"]
    assert result.diagnosis.passed  # type: ignore[attr-defined]
    statuses = [s.status for s in result.diagnosis.stages]  # type: ignore[attr-defined]
    assert statuses == ["pass", "pass", "pass", "pass"]


def test_page_break_before_the_value_loses_it_in_retrieval() -> None:
    variant = Variant(
        "split",
        (Edit("boundary_shift", "max_pressure", {"mode": "page_split", "where": "before_value"}),),
        "split",
    )
    result = _run(variant)["q_max_pressure"]
    assert not result.diagnosis.passed  # type: ignore[attr-defined]
    assert result.diagnosis.failed_stage == "retrieval"  # type: ignore[attr-defined]
    assert result.diagnosis.status("extraction") == "pass"  # type: ignore[attr-defined]
