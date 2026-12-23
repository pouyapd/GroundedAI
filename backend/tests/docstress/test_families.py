"""The four Phase 2 edit families: what they change and what they expect."""

from __future__ import annotations

import pytest

from docstress.edits import (
    ORIGINAL,
    EditError,
    generate_variants,
    prepare,
    to_prose,
    to_table,
)
from docstress.model import builtin_suite
from docstress.values import restated, states

SUITE = builtin_suite("arden_hx200")
VARIANTS = {v.id: v for v in generate_variants(SUITE)}


def test_every_family_is_generated() -> None:
    families = {v.family for v in VARIANTS.values()}
    assert families == {
        "value_change",
        "boundary_shift",
        "unit_restate",
        "structure_change",
        "superseded_edition",
        "question_paraphrase",
    }


def test_unit_restate_writes_another_form_that_the_oracle_accepts() -> None:
    prepared = prepare(SUITE, VARIANTS["unit_restate/max_ambient"])
    location = prepared.rendered.locations["max_ambient"]
    assert "40 degrees Celsius" in location.sentence
    assert "°C" not in location.sentence
    assert prepared.expectations["q_max_ambient"].expected.text == "40 °C"
    for fact in SUITE.facts.values():
        form = restated(fact.value)
        assert form is None or states(form, fact.value)
    assert "unit_restate/service_interval" not in VARIANTS  # months: no second form


def test_structure_change_moves_between_prose_and_table() -> None:
    table = prepare(SUITE, VARIANTS["structure_change/max_ambient/to_table"])
    assert table.rendered.locations["max_ambient"].sentence == "Maximum ambient temperature 40 °C"
    prose = prepare(SUITE, VARIANTS["structure_change/weight/to_prose"])
    assert prose.rendered.locations["weight"].sentence == "The net weight is 86 kg."
    with pytest.raises(EditError):
        to_prose(SUITE, "max_ambient")
    with pytest.raises(EditError):
        to_table(SUITE, "weight")


def test_superseded_edition_keeps_the_old_document_marked() -> None:
    prepared = prepare(SUITE, VARIANTS["superseded_edition/max_pressure"])
    names = [d.filename for d in prepared.rendered.documents]
    assert "arden_hx200_manual_superseded_edition.pdf" in names
    old = prepared.rendered.document("arden_hx200_manual_superseded_edition.pdf")
    current = prepared.rendered.document("arden_hx200_manual.pdf")
    assert "superseded" in old.pages[0]
    assert states(" ".join(old.pages), SUITE.facts["max_pressure"].value)
    assert states(" ".join(current.pages), SUITE.facts["max_pressure"].alternative)
    expectation = prepared.expectations["q_max_pressure"]
    assert expectation.expected.text == "10 bar"
    assert [v.text for v in expectation.forbidden] == ["8 bar"]
    assert expectation.location.filename == "arden_hx200_manual.pdf"


def test_question_paraphrase_changes_only_the_question() -> None:
    prepared = prepare(SUITE, VARIANTS["question_paraphrase/q_weight/1"])
    original = prepare(SUITE, ORIGINAL)
    assert [d.sha256 for d in prepared.rendered.documents] == [
        d.sha256 for d in original.rendered.documents
    ]
    (question,) = prepared.questions
    assert question.id == "q_weight"
    assert question.text == "How heavy is the HX-200?"
