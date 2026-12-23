"""Rendering is the ground truth: locations must match the PDF a target receives."""

from __future__ import annotations

import io
import json

import pytest
from pypdf import PdfReader

from docstress.edits import ORIGINAL, Edit, Variant, generate_variants, prepare
from docstress.model import BUILTIN_SUITES, Suite, SuiteError, builtin_suite
from docstress.oracle import normalise

SUITE = builtin_suite("arden_hx200")


def _variant(fact: str, **params: object) -> Variant:
    return Variant("test", (Edit("boundary_shift", fact, dict(params)),), "test")


def test_rendering_is_deterministic() -> None:
    first = prepare(SUITE, ORIGINAL).rendered
    second = prepare(SUITE, ORIGINAL).rendered
    assert [d.sha256 for d in first.documents] == [d.sha256 for d in second.documents]


def test_pdf_text_matches_the_recorded_pages_for_every_variant() -> None:
    for variant in [ORIGINAL, *generate_variants(SUITE)]:
        for document in prepare(SUITE, variant).rendered.documents:
            pages = PdfReader(io.BytesIO(document.pdf)).pages
            extracted = [normalise(page.extract_text()) for page in pages]
            assert extracted == [normalise(text) for text in document.pages], variant.id


def test_fragments_are_on_their_pages() -> None:
    rendered = prepare(SUITE, ORIGINAL).rendered
    for location in rendered.locations.values():
        pages = rendered.document(location.filename).pages
        for page, fragment in location.fragments:
            assert normalise(fragment) in normalise(pages[page - 1])
        assert location.value_page in location.pages


def test_page_split_before_value_moves_the_value_to_the_next_page() -> None:
    original = prepare(SUITE, ORIGINAL).rendered.locations["max_pressure"]
    split = prepare(SUITE, _variant("max_pressure", mode="page_split", where="before_value"))
    location = split.rendered.locations["max_pressure"]
    assert original.pages == (original.value_page,)
    assert len(location.pages) == 2
    assert location.value_page == location.pages[1]
    assert location.fragments[1][1].startswith("8 bar")
    assert location.sentence == original.sentence  # the words are unchanged


def test_filler_moves_the_fact_but_keeps_its_sentence() -> None:
    original = prepare(SUITE, ORIGINAL).rendered
    shifted = prepare(SUITE, _variant("clearance", mode="filler", chars=300)).rendered
    assert shifted.locations["clearance"].sentence == original.locations["clearance"].sentence
    manual = "arden_hx200_manual.pdf"
    assert len("".join(shifted.document(manual).pages)) > len(
        "".join(original.document(manual).pages)
    )


def test_value_change_expects_the_new_value_and_forbids_the_old() -> None:
    variant = next(v for v in generate_variants(SUITE) if v.id == "value_change/max_ambient")
    prepared = prepare(SUITE, variant)
    expectation = prepared.expectations["q_max_ambient"]
    assert expectation.expected.text == "45 °C"
    assert [v.text for v in expectation.forbidden] == ["40 °C"]
    assert [q.id for q in prepared.questions] == ["q_max_ambient"]
    assert "45 °C" in expectation.location.sentence


def test_no_variant_leaves_the_layout_unchanged() -> None:
    original = prepare(SUITE, ORIGINAL).rendered
    for variant in generate_variants(SUITE):
        if variant.family == "question_paraphrase":  # changes the question, not the documents
            continue
        rendered = prepare(SUITE, variant).rendered
        assert [d.sha256 for d in rendered.documents] != [d.sha256 for d in original.documents], (
            variant.id
        )


def test_a_fact_placed_twice_is_refused() -> None:
    data = json.loads((BUILTIN_SUITES / "arden_hx200.json").read_text(encoding="utf-8"))
    data["documents"][0]["blocks"].append({"kind": "paragraph", "text": "Again {fact:weight}."})
    with pytest.raises(SuiteError, match="placed once"):
        Suite.from_dict(data)
