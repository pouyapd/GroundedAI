"""Nothing that belongs to a value may be lost in a comparison of two editions, and what a
reviewer must look at first is flagged. Until 2026-12-10 the changes of the first test were
counted as unchanged sentences."""

from __future__ import annotations

import pytest

from groundedai.comparison.editions import Comparison, compare
from groundedai.comparison.wording import signals, tokens

CONTEXT = "The device is kept under the stated conditions"


def _compare(old: str, new: str) -> Comparison:
    return compare([(5, f"{CONTEXT}, {old}.")], [(5, f"{CONTEXT}, {new}.")])


@pytest.mark.parametrize(
    ("old", "new", "signal"),
    [
        ("stored at -20 °C", "stored at 20 °C", "figures: -20 -> 20"),
        ("stored at \N{MINUS SIGN}20 °C", "stored at 20 °C", "figures: -20 -> 20"),
        ("a pressure ≥ 10 bar", "a pressure ≤ 10 bar", "figures: ≥ 10 bar -> ≤ 10 bar"),
        ("a risk <5", "a risk >5", "figures: < 5 -> > 5"),
        ("p < 0.05", "p ≤ 0.05", "figures: < 0.05 -> ≤ 0.05"),
        ("a fee of €100", "a fee of £100", "figures: € 100 -> £ 100"),
        ("a share of 5 %", "a share of 5", "figures: 5 % -> 5"),
        ("a dose of 1.5 ml", "a dose of 15 ml", "figures: 1.5 -> 15"),
        ("a dose of 1,5 ml", "a dose of 15 ml", "figures: 1,5 -> 15"),
        ("from 10:30", "from 1030", "figures: 10:30 -> 1030"),
        ("a load of 5 mW", "a load of 5 MW", "figures: 5 mw -> 5 mega-w"),
        ("a dose of 5 mg", "a dose of 5 g", "figures: 5 mg -> 5 g"),
        ("a dose of 5 µg", "a dose of 5 mg", "figures: 5 μg -> 5 mg"),
        ("about 10² cells", "about 10⁶ cells", "figures: 10^2 -> 10^6"),
        ("an area of 5 m²", "a volume of 5 m³", "figures: 5 m^2 -> 5 m^3"),
        ("½ tablet", "2 tablets", "figures: 1/2 -> 2"),
        ("below 30 °C", "below 30 °F", "figures: 30 °C -> 30 °F"),
    ],
)
def test_a_changed_value_is_reported_and_flagged(old: str, new: str, signal: str) -> None:
    (change,) = _compare(old, new).changes
    assert signal in change.signals


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("a size of 10–20 mm", "a size of 10-20 mm"),
        ("a size of 10 – 20 mm", "a size of 10–20 mm"),
        ("a share of 5%", "a share of 5 %"),
        ("a dose of 10mg", "a dose of 10 mg"),
        ("a “safe” device", 'a "safe" device'),
        ("a keep-out area", "a keep out area"),
        ("a post-market study", "a post- market study"),
        ("values >= 10", "values ≥ 10"),
        ("guidance MDCG 2019-11", "guidance MDCG 2019\N{EN DASH}11"),
        ("the se rvice", "the service"),
    ],
)
def test_layout_and_spelling_of_symbols_are_not_changes(old: str, new: str) -> None:
    assert not _compare(old, new).changes


def test_separate_figures_are_not_run_together() -> None:
    assert _compare("classes 1 5 and 6", "classes 15 and 6").changes
    # "is 1" is not found at the start of "is 15".
    assert _compare("the number of samples is 1", "the number of samples is 15").changes


@pytest.mark.parametrize(
    ("old", "new", "signal"),
    [
        ("Report in 10 working days.", "Report in 10 days.", "figures: 10 working days -> 10 day"),
        ("Keep it for 2 years.", "Keep it for 2 months.", "figures: 2 year -> 2 month"),
        (
            "Deaths are reported in 10 days and others in 15 days.",
            "Deaths are reported in 15 days and others in 10 days.",
            "figures in another order: 10 day, 15 day -> 15 day, 10 day",
        ),
        ("10 % of 20 units", "20 % of 10 units", "figures: 10 %, 20 -> 10, 20 %"),
        ("at least 10 samples", "at most 10 samples", "limit wording: at least -> at most"),
        ("not more than 10", "more than 10", "limit wording: at most -> more than"),
        ("sent before delivery", "sent after delivery", "limit wording: before -> after"),
        ("audited annually", "audited monthly", "interval: yearly -> monthly"),
        ("Devices are tested.", "Devices are tested unless unique.", "conditions: none -> unless"),
        ("a doctor and a nurse sign", "a doctor or a nurse sign", "conditions: and -> or"),
        ("all devices are tested", "some devices are tested", "conditions: all -> some"),
        ("The body certifies it.", "The body verifies it.", "what is done: certify -> verify"),
        (
            "tested by the importer",
            "tested by the manufacturer",
            "who acts: importer -> manufacturer",
        ),
    ],
)
def test_changes_of_meaning_are_flagged(old: str, new: str, signal: str) -> None:
    assert signal in signals(old, new)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("audited annually", "audited yearly"),
        ("The body certifies it.", "It is certified by the body."),
        ("The manufacturers keep it.", "The manufacturer keeps it."),
        ("The files are kept.", "The files and the records are kept."),
        ("kept for fifteen days", "kept for 15 days"),
    ],
)
def test_other_rewordings_raise_no_flag(old: str, new: str) -> None:
    assert signals(old, new) == ()


def test_rows_of_a_table() -> None:
    head = "Periods depend on the class of the device.\nClass Period Report\n"
    rows = [
        "Class I 5 years none",
        "Class IIa 10 years annual",
        "Class IIb 10 years annual",
        "Class III 15 years monthly",
    ]
    tail = "\nThe periods start on the day of delivery."

    def changes(new_rows: list[str]) -> list[tuple[str, tuple[str, ...]]]:
        result = compare(
            [(7, head + "\n".join(rows) + tail)], [(8, head + "\n".join(new_rows) + tail)]
        )
        assert all(8 in (change.new_pages or (8,)) for change in result.changes)
        return [(change.new_text or change.old_text, change.signals) for change in result.changes]

    assert changes([*rows[:2], "Class IIb 12 years annual", rows[3]]) == [
        ("Class IIb 12 years annual", ("figures: 10 -> 12",))
    ]
    swapped = [rows[0], "Class IIa 15 years annual", rows[2], "Class III 10 years monthly"]
    assert [signal for _, (signal,) in changes(swapped)] == [
        "figures: 10 -> 15",
        "figures: 15 -> 10",
    ]
    assert changes([*rows[:2], "Class IIa 10 years monthly", *rows[3:]])  # an interval in a cell
    added = "Class IIa implantable 12 years annual"
    assert [text for text, _ in changes([*rows[:2], added, *rows[2:]])] == [added]
    assert [text for text, _ in changes([rows[0], *rows[2:]])] == [rows[1]]
    assert changes(rows[::-1]) == []  # the same rows in another order only moved


def test_two_cells_that_change_places_are_flagged() -> None:
    result = compare([(7, "Limits\n10 20 30\n40 50 60")], [(7, "Limits\n10 20 30\n50 40 60")])
    (change,) = result.changes
    assert change.signals[0].startswith("figures in another order")


def test_codes_stay_whole() -> None:
    assert tokens("Error E07 on SX5") == ("error", "e07", "on", "sx5")
