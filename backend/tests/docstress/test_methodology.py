"""The method itself: statistics, flips, pairing, suite rules, and every built-in suite.

The statistics are checked against independent derivations (the Wilson bounds as the roots of
their defining quadratic, the exact McNemar p-value as a binomial tail). The suite guarantees
(perfect control never fails, planted bugs are found at their stage, rendering and the PDF text
agree, replay and shrinking reproduce) are checked on every built-in suite, not only the first.
"""

from __future__ import annotations

import io
import json
import math
from collections import Counter
from functools import cache

import pytest
from pypdf import PdfReader

from docstress.case import make_case, replay
from docstress.edits import ORIGINAL, generate_variants, prepare
from docstress.model import BUILTIN_SUITES, Suite, SuiteError, load_suite
from docstress.oracle import normalise
from docstress.report import build_report
from docstress.runner import RunResult, TargetSpec, run_prepared, run_suite
from docstress.shrink import shrink
from docstress.stats import Z95, mcnemar_exact, wilson
from docstress.targets.planted import predicted_failures
from docstress.validate import validate
from docstress.values import Value, restated, states

SUITE_PATHS = sorted(BUILTIN_SUITES.glob("*.json"))
SUITE_IDS = [path.stem for path in SUITE_PATHS]


@cache
def _suite(name: str) -> Suite:
    return load_suite(BUILTIN_SUITES / f"{name}.json")


@cache
def _controls_run(name: str) -> RunResult:
    suite = _suite(name)
    return run_suite(suite, [TargetSpec("reference"), TargetSpec("reference-blind")])


# ---------------------------------------------------------------------------- statistics
def _wilson_by_quadratic(k: int, n: int) -> tuple[float, float]:
    # The Wilson bounds are the p with (p - k/n)^2 = z^2 p (1 - p) / n.
    phat, z2 = k / n, Z95 * Z95
    a = 1 + z2 / n
    b = -(2 * phat + z2 / n)
    c = phat * phat
    root = math.sqrt(b * b - 4 * a * c)
    return (-b - root) / (2 * a), (-b + root) / (2 * a)


@pytest.mark.parametrize(("k", "n"), [(0, 10), (5, 10), (8, 10), (10, 10), (1, 1), (37, 134)])
def test_wilson_interval_matches_its_definition(k: int, n: int) -> None:
    low, high = wilson(k, n) or (None, None)
    expected_low, expected_high = _wilson_by_quadratic(k, n)
    assert low == pytest.approx(max(0.0, expected_low), abs=1e-9)
    assert high == pytest.approx(min(1.0, expected_high), abs=1e-9)
    assert low <= k / n <= high


def test_wilson_known_values_and_empty_sample() -> None:
    assert wilson(0, 10) == pytest.approx((0.0, 0.2775), abs=1e-4)
    assert wilson(5, 10) == pytest.approx((0.2366, 0.7634), abs=1e-4)
    assert wilson(0, 0) is None


@pytest.mark.parametrize(
    ("only_a", "only_b", "p"),
    [(0, 0, 1.0), (0, 5, 0.0625), (1, 9, 22 / 1024), (5, 5, 1.0), (3, 12, 0.03515625)],
)
def test_exact_mcnemar_is_a_two_sided_binomial_tail(only_a: int, only_b: int, p: float) -> None:
    assert mcnemar_exact(only_a, only_b) == pytest.approx(p)
    assert mcnemar_exact(only_b, only_a) == pytest.approx(p)


# ------------------------------------------------------------------- flips and pairing
def test_flips_are_counted_only_against_a_passed_baseline() -> None:
    suite = _suite("arden_hx200")
    run = run_suite(suite, [TargetSpec("naive")])
    original = {r.question.id: r.diagnosis.passed for r in run.results if r.variant is ORIGINAL}
    for r in run.results:
        assert r.baseline_passed == original[r.question.id]
        assert r.flipped == (
            r.variant is not ORIGINAL and original[r.question.id] and not r.diagnosis.passed
        )
    report = build_report(run)
    flip = report["targets"]["naive"]["overall"]["flip"]
    edited = [r for r in run.results if r.variant is not ORIGINAL]
    assert flip["n"] == sum(original[r.question.id] for r in edited)
    assert flip["k"] == sum(r.flipped for r in edited)
    assert 0 < flip["k"] < flip["n"]


def test_comparisons_pair_the_same_tests() -> None:
    report = build_report(_controls_run("kestrel_sla"))
    (comparison,) = report["comparisons"]
    assert comparison["paired_tests"] == report["targets"]["reference"]["overall"]["tests"]
    # Both controls give the same answers, so no test separates them.
    assert comparison["only_a_passed"] == comparison["only_b_passed"] == 0
    assert comparison["mcnemar_p"] == 1.0


# ------------------------------------------------------------------------ every suite
@pytest.mark.parametrize("name", SUITE_IDS)
def test_the_perfect_control_never_fails_on_any_suite(name: str) -> None:
    run = _controls_run(name)
    reference = [r for r in run.results if r.target == "reference"]
    assert reference
    assert all(r.diagnosis.passed for r in reference)
    blind = [r for r in run.results if r.target == "reference-blind"]
    assert all(r.diagnosis.passed for r in blind)
    for r in blind:
        assert r.diagnosis.status("extraction") == "unobservable"
        assert r.diagnosis.status("retrieval") == "unobservable"
        assert r.diagnosis.status("citation") == "unobservable"


@pytest.mark.parametrize("name", SUITE_IDS)
def test_planted_bugs_are_found_at_their_stage_on_every_suite(name: str) -> None:
    for check in validate(_suite(name)):
        assert check.ok, check.to_dict()
        assert check.detected == check.predicted > 0


@pytest.mark.parametrize("name", SUITE_IDS)
def test_every_family_applies_and_every_variant_changes_something(name: str) -> None:
    suite = _suite(name)
    variants = generate_variants(suite)
    families = Counter(v.family for v in variants)
    for family in ("value_change", "boundary_shift", "structure_change", "superseded_edition"):
        assert families[family] >= len(suite.facts) - 2, family
    assert families["question_paraphrase"] == sum(len(q.paraphrases) for q in suite.questions)
    original = prepare(suite, ORIGINAL)
    for variant in variants:
        prepared = prepare(suite, variant)
        changed_docs = [d.sha256 for d in prepared.rendered.documents] != [
            d.sha256 for d in original.rendered.documents
        ]
        changed_question = any(q.text != suite.question(q.id).text for q in prepared.questions)
        assert changed_docs or changed_question, variant.id


@pytest.mark.parametrize("name", SUITE_IDS)
def test_rendering_is_deterministic_and_matches_the_pdf_text(name: str) -> None:
    suite = _suite(name)
    variants = [ORIGINAL, *generate_variants(suite)]
    for variant in variants[:: max(1, len(variants) // 12)]:
        first = prepare(suite, variant).rendered
        second = prepare(suite, variant).rendered
        assert [d.sha256 for d in first.documents] == [d.sha256 for d in second.documents]
        for document in first.documents:
            pages = PdfReader(io.BytesIO(document.pdf)).pages
            extracted = [normalise(page.extract_text()) for page in pages]
            assert extracted == [normalise(text) for text in document.pages], variant.id
        for location in first.locations.values():
            pages_text = first.document(location.filename).pages
            for page, fragment in location.fragments:
                assert normalise(fragment) in normalise(pages_text[page - 1])


@pytest.mark.parametrize("name", SUITE_IDS)
def test_expected_answers_follow_the_edit(name: str) -> None:
    suite = _suite(name)
    for variant in generate_variants(suite, families=("value_change", "superseded_edition")):
        prepared = prepare(suite, variant)
        fact = suite.facts[variant.fact or ""]
        for expectation in prepared.expectations.values():
            assert expectation.expected == fact.alternative
            assert expectation.forbidden == (fact.value,)
        texts = " ".join(" ".join(d.pages) for d in prepared.rendered.documents)
        assert states(texts, fact.alternative)
        old_present = states(texts, fact.value)
        assert old_present == (variant.family == "superseded_edition"), variant.id


def test_failures_of_a_new_suite_replay_and_shrink() -> None:
    suite = _suite("harbor_ebike")
    spec = TargetSpec("planted-citation")
    # A layout edit whose fact the planted bug must cite wrongly (value not on page 1).
    prepared = next(
        p
        for v in generate_variants(suite, families=("boundary_shift",))
        if predicted_failures(spec.name, p := prepare(suite, v))
    )
    failing = [r for r in run_prepared(prepared, spec.build, spec.name) if not r.diagnosis.passed]
    assert failing
    result = failing[0]
    documents = {d.filename: d.sha256 for d in prepared.rendered.documents}
    case = make_case(suite, spec, {}, result, documents)
    assert replay(case).reproduced
    shrunk = shrink(case)
    assert shrunk.blocks_after < shrunk.blocks_before
    assert shrunk.case["diagnosis"]["failed_stage"] == "citation"
    assert replay(shrunk.case).reproduced


# ------------------------------------------------------------------------- suite rules
def _arden() -> dict:
    return json.loads((BUILTIN_SUITES / "arden_hx200.json").read_text(encoding="utf-8"))


def test_a_value_also_written_literally_is_refused() -> None:
    data = _arden()
    data["documents"][1]["blocks"].append({"kind": "paragraph", "text": "It weighs 86 kg."})
    with pytest.raises(SuiteError, match="written literally"):
        Suite.from_dict(data)


def test_an_alternative_already_in_the_documents_is_refused() -> None:
    data = _arden()
    data["documents"][1]["blocks"].append(
        {"kind": "paragraph", "text": "A larger model weighs 92 kg."}
    )
    with pytest.raises(SuiteError, match="written literally"):
        Suite.from_dict(data)


def test_two_facts_that_can_read_as_the_same_value_are_refused() -> None:
    data = _arden()
    warranty = next(f for f in data["facts"] if f["id"] == "warranty")
    warranty["value"] = {"number": 12, "unit": "month"}  # the service interval is 12 months
    with pytest.raises(SuiteError, match="can both read as"):
        Suite.from_dict(data)


def test_long_labels_and_figures_in_filler_are_refused() -> None:
    data = _arden()
    data["facts"][0]["label"] = "A label far too long to leave a gap before the value"
    with pytest.raises(SuiteError, match="longer than"):
        Suite.from_dict(data)
    data = _arden()
    data["filler"] = ["Check the unit every 3 months."]
    with pytest.raises(SuiteError, match="figures"):
        Suite.from_dict(data)


def test_suite_options_round_trip() -> None:
    suite = _suite("northwind_handbook")
    assert suite.filler
    assert suite.superseded_notice
    again = Suite.from_dict(json.loads(json.dumps(suite.to_dict())))
    assert again.filler == suite.filler
    assert again.superseded_notice == suite.superseded_notice


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (Value(25, "day"), "up to 25 days per year"),
        (Value(16, "week"), "16 weeks of leave"),
        (Value(250, "GB"), "250 gigabytes"),
        (Value(15000, "rpm"), "15,000 rpm"),
        (Value(2, "mL"), "a 2 ml tube"),
        (Value(500, "Wh"), "500 watt-hours"),
        (Value(90, "km"), "about 90 kilometres"),
        (Value(25, "km/h"), "25 kilometres per hour"),
        (Value(15, "s"), "within 15 seconds"),
    ],
)
def test_new_units_accept_their_written_forms(value: Value, text: str) -> None:
    assert states(text, value)
    assert states(value.text, value)
    form = restated(value)
    if form is not None:
        assert states(form, value)


def test_new_units_do_not_overlap() -> None:
    assert not states("500 Wh", Value(500, "W"))
    assert not states("90 km", Value(90, "km/h"))
    assert not states("2 mL", Value(2, "m"))
    # "25 km/h" does read as 25 km; the suite rules refuse a km fact and a km/h fact that could
    # be confused this way.
    assert states("25 km/h", Value(25, "km"))
    data = _arden()
    data["facts"][0]["value"] = {"number": 25, "unit": "km"}
    data["facts"][0]["alternative"] = {"number": 30, "unit": "km"}
    data["facts"][1]["value"] = {"number": 25, "unit": "km/h"}
    data["facts"][1]["alternative"] = {"number": 20, "unit": "km/h"}
    with pytest.raises(SuiteError, match="can both read as"):
        Suite.from_dict(data)
