"""Which numbers are references, and above all which are not: a limit must stay a figure."""

from __future__ import annotations

import pytest

from groundedai.comparison.editions import signals
from groundedai.core.references import without_references


@pytest.mark.parametrize(
    ("text", "references"),
    [
        ("Article 120(3c) applies", {"article 120(3c)"}),
        ("see Rules 3 to 5.", {"rules 3 to 5"}),
        ("Regulation (EU) 2017/745 and 93/42/EEC", {"2017/745", "93/42/eec"}),
        ("as in EN ISO 13485:2016", {"en iso 13485:2016"}),
        ("see Figure 2 and MDCG 2019-11", {"figure 2", "mdcg 2019-11"}),
        ("§ 5 and section 4.2.1", {"§ 5", "section 4.2.1"}),
    ],
)
def test_references_are_recognised(text: str, references: set[str]) -> None:
    rest, found = without_references(text)
    assert found == references
    assert not any(char.isdigit() for char in rest)


@pytest.mark.parametrize(
    ("text", "amount"),
    [
        ("Section 3 and 15 days later", "15"),
        ("under Article 10, 15 visitors are allowed", "15"),
        ("at this point 15 patients are enrolled", "15"),
        ("Section 4, 20 % of the samples", "20"),
        ("the blood pressure is 120/80 mmHg", "120"),
        ("a cross section 15 mm wide", "15"),
        ("in part 30 hours are enough", "30"),
        ("step 5 minutes further", "5"),
        ("available 24/7 for 10 sites", "24"),
    ],
)
def test_an_amount_next_to_a_reference_stays_an_amount(text: str, amount: str) -> None:
    rest, _ = without_references(text)
    assert amount in rest


def test_a_changed_limit_is_a_figure_and_a_changed_article_is_a_reference() -> None:
    old = "Under Article 10, incidents are reported within 15 days."
    assert signals(old, old.replace("15", "10")) == ("figures: 15 -> 10",)
    assert signals(old, old.replace("Article 10", "Article 12")) == ("references changed",)
    # Both at once: the figure is named and not drowned by the reference.
    both = "Under Article 12, incidents are reported within 10 days."
    assert signals(old, both) == ("figures: 15 -> 10", "references changed")


def test_the_number_of_a_regulation_is_not_a_changed_figure() -> None:
    assert signals("", "It follows Regulation (EU) 2017/745.") == ("references changed",)
    assert signals("It follows Directive 93/42/EEC.", "It follows ISO 14971.") == (
        "references changed",
    )
