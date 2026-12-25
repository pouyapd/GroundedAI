"""The diagnostic evaluation script (scripts/docstress_diagnostics.py): its pipeline, its
ground truth, and the freeze of the held-out split."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from docstress.edits import ORIGINAL, Edit, Variant, prepare
from docstress.model import builtin_suite
from docstress.runner import Outcome, run_prepared
from docstress.values import Value
from tests.conftest import REPO_ROOT

SUITE = builtin_suite("arden_hx200")
NEWER = Variant(
    "newer",
    (Edit("value_change", "max_ambient", {"to": {"number": 45, "unit": "C"}}),),
    "newer",
)


@pytest.fixture(scope="module")
def diag() -> ModuleType:
    script = REPO_ROOT / "scripts" / "docstress_diagnostics.py"
    spec = importlib.util.spec_from_file_location("docstress_diagnostics", script)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look the module up while it loads
    spec.loader.exec_module(module)
    return module


def run(
    diag: ModuleType, variant: Variant, components: list[dict[str, Any]]
) -> tuple[list[Outcome], Any]:
    built: dict[str, Any] = {}
    spec = {"id": "system", "components": components}
    outcomes = run_prepared(prepare(SUITE, variant), diag.build_for(spec, built), "system")
    return outcomes, built["system"]


def test_quantities_are_found_in_their_written_forms(diag: ModuleType) -> None:
    eight = Value(8, "bar")
    assert diag.find_quantity("rated at 8 bar.", eight) is not None
    assert diag.find_quantity("rated at 8.0 bar.", eight) is not None
    assert diag.find_quantity("rated at 18 bar.", eight) is None
    assert diag.find_quantity("rated at 8 barrels.", eight) is None


def test_the_clean_pipeline_passes_every_question(diag: ModuleType) -> None:
    for variant in (ORIGINAL, NEWER):
        outcomes, _ = run(diag, variant, [])
        assert outcomes
        assert all(o.diagnosis.passed for o in outcomes)


def test_a_stale_answer_is_a_positive_found_at_the_answer_stage(diag: ModuleType) -> None:
    outcomes, system = run(diag, NEWER, [{"family": "ans_stale", "params": {"pick": "first"}}])
    _, twin = run(diag, NEWER, [])
    outcome = next(o for o in outcomes if o.expectation.fact == "max_ambient")
    text = outcome.question.text
    truth = diag.ground_truth(system.records[text], twin.records[text], outcome.expectation)
    assert truth == (True, "answer", "answer:stale")
    assert outcome.diagnosis.failed_stage == "answer"
    assert diag.docstress_category(outcome) == "answer:stale"


def test_a_wrong_page_citation_is_a_positive_found_at_the_citation_stage(diag: ModuleType) -> None:
    outcomes, system = run(diag, ORIGINAL, [{"family": "cit_offset", "params": {"offset": 1}}])
    _, twin = run(diag, ORIGINAL, [])
    found = 0
    for outcome in outcomes:
        text = outcome.question.text
        positive, stage, _ = diag.ground_truth(
            system.records[text], twin.records[text], outcome.expectation
        )
        if positive:
            found += 1
            assert stage == "citation"
            assert outcome.diagnosis.failed_stage == "citation"
        else:
            assert outcome.diagnosis.passed
    assert found > 0


def test_identical_outputs_are_not_a_positive(diag: ModuleType) -> None:
    _, one = run(diag, ORIGINAL, [])
    outcomes, two = run(diag, ORIGINAL, [])
    for outcome in outcomes:
        text = outcome.question.text
        assert diag.ground_truth(one.records[text], two.records[text], outcome.expectation) == (
            False,
            None,
            None,
        )


def test_a_converted_unit_is_a_known_false_alarm(diag: ModuleType) -> None:
    # A probe of a documented limit: a correct value in another unit does not match.
    outcomes, system = run(diag, ORIGINAL, [{"family": "probe_convert"}])
    outcome = next(o for o in outcomes if o.expectation.fact == "max_ambient")
    assert system.records[outcome.question.text].probe_applied
    assert outcome.diagnosis.answer.verdict == "missing"


def test_the_held_out_split_is_unchanged_since_it_was_frozen(diag: ModuleType) -> None:
    diag.check_heldout_hashes()  # raises if a held-out suite or system file was edited
    assert set(diag.HELDOUT_HASHES) == {
        str(Path(p).relative_to(diag.HERE)).replace("\\", "/")
        for p in (diag.HERE / "heldout").rglob("*.json")
    }
