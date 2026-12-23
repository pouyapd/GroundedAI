"""The value matcher decides every verdict, so its edge cases are pinned here."""

from __future__ import annotations

import pytest

from docstress.values import Value, find_value, states

FORTY = Value(40, "C")


@pytest.mark.parametrize(
    "text",
    [
        "never above 40 °C.",
        "never above 40°C.",
        "never above 40.0 °C",
        "up to 40 degrees Celsius",
        "(40 ° C)",
        "40-°C",
    ],
)
def test_states_accepts_written_forms(text: str) -> None:
    assert states(text, FORTY)


@pytest.mark.parametrize(
    "text",
    [
        "never above 140 °C",  # a longer number
        "never above 40.5 °C",  # a decimal continuation
        "never above 40 °F",  # another unit
        "never above 40",  # no unit
        "never above 1,40 °C",
        "45 °C",
    ],
)
def test_states_rejects_other_values(text: str) -> None:
    assert not states(text, FORTY)


def test_unit_is_not_a_prefix_of_a_word() -> None:
    assert not states("6 barrels", Value(6, "bar"))
    assert states("6 bar.", Value(6, "bar"))


def test_thousands_and_percent_forms() -> None:
    assert states("after 2,000 hours", Value(2000, "h"))
    assert states("after 2000 h of operation", Value(2000, "h"))
    assert states("at 95% humidity", Value(95, "%"))
    assert states("at 95 percent humidity", Value(95, "%"))


def test_text_and_spans() -> None:
    assert FORTY.text == "40 °C"
    assert Value(2.5, "kg").text == "2.5 kg"
    assert Value(95, "%").text == "95%"
    assert find_value("from 5 °C to 40 °C", FORTY) == [(13, 18)]


def test_unknown_unit_is_refused() -> None:
    with pytest.raises(ValueError, match="Unknown unit"):
        Value(1, "furlong")
