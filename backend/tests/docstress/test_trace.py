"""Stage attribution on hand-made observations: no stage is guessed."""

from __future__ import annotations

from docstress.edits import ORIGINAL, Edit, Expectation, Variant, prepare
from docstress.model import builtin_suite
from docstress.targets.base import Citation, Observation, Passage
from docstress.trace import diagnose

SUITE = builtin_suite("arden_hx200")
PREPARED = prepare(SUITE, ORIGINAL)
EXPECT: Expectation = PREPARED.expectations["q_max_ambient"]
LOCATION = EXPECT.location
PAGES = {d.filename: list(d.pages) for d in PREPARED.rendered.documents}
GOLD = Passage(LOCATION.filename, LOCATION.pages, LOCATION.sentence)
RIGHT_PAGE = Citation(LOCATION.filename, LOCATION.value_page)


def test_full_pass() -> None:
    diagnosis = diagnose(EXPECT, Observation("40 °C", False, (GOLD,), (RIGHT_PAGE,)), PAGES)
    assert diagnosis.passed
    assert [s.status for s in diagnosis.stages] == ["pass"] * 4
    assert diagnosis.failed_stage is None


def test_wrong_page_is_a_citation_failure() -> None:
    wrong = Citation(LOCATION.filename, LOCATION.value_page + 1)
    diagnosis = diagnose(EXPECT, Observation("40 °C", False, (GOLD,), (wrong,)), PAGES)
    assert not diagnosis.passed
    assert diagnosis.failed_stage == "citation"
    assert diagnosis.attribution == "exact"


def test_missing_evidence_is_a_retrieval_failure() -> None:
    other = Passage(LOCATION.filename, (1,), "Keep loose clothing away from the cooling fan.")
    diagnosis = diagnose(EXPECT, Observation("35 °C", False, (other,), ()), PAGES)
    assert diagnosis.failed_stage == "retrieval"
    assert diagnosis.status("citation") == "not_reached"
    assert diagnosis.answer.verdict == "missing"


def test_lost_text_is_an_extraction_failure() -> None:
    pages = {name: list(texts) for name, texts in PAGES.items()}
    pages[LOCATION.filename][LOCATION.value_page - 1] = "garbled"
    diagnosis = diagnose(EXPECT, Observation(None, True, (), ()), pages)
    assert diagnosis.failed_stage == "extraction"


def test_hidden_stages_are_unobservable_not_guessed() -> None:
    diagnosis = diagnose(EXPECT, Observation("It is 35 °C.", False), None)
    assert diagnosis.status("extraction") == "unobservable"
    assert diagnosis.status("retrieval") == "unobservable"
    assert diagnosis.failed_stage == "answer"
    assert diagnosis.attribution == "upstream_unobservable"


def test_correct_answer_without_citations_passes_with_citation_unobservable() -> None:
    diagnosis = diagnose(EXPECT, Observation("40 °C", False), None)
    assert diagnosis.passed
    assert diagnosis.status("citation") == "unobservable"


def test_a_stage_failure_behind_a_correct_answer_is_latent() -> None:
    diagnosis = diagnose(EXPECT, Observation("40 °C", False, (), (RIGHT_PAGE,)), PAGES)
    assert diagnosis.passed
    assert diagnosis.latent == ("retrieval",)


def test_stale_and_ambiguous_verdicts() -> None:
    variant = Variant(
        "v",
        (Edit("value_change", "max_ambient", {"to": {"number": 45, "unit": "C"}}),),
        "v",
    )
    expectation = prepare(SUITE, variant).expectations["q_max_ambient"]
    stale = diagnose(expectation, Observation("No more than 40 °C.", False), None)
    both = diagnose(expectation, Observation("40 °C or 45 °C.", False), None)
    assert stale.answer.verdict == "stale"
    assert both.answer.verdict == "ambiguous"
    assert not both.passed
