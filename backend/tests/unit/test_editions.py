"""Edition comparison: what changed between two editions, on which pages, and what to check."""

from __future__ import annotations

from groundedai.comparison.editions import compare, layout_lines, sentences, signals

HEADER_OLD = "Medical Device Coordination Group Document MDCG 2099-1"
HEADER_NEW = "Medical Device Coordination Group Document MDCG 2099-1 Rev.1"


def _pages(header: str, bodies: list[str]) -> list[tuple[int | None, str]]:
    return [(n, f"{header}\nPage {n} of {len(bodies)}\n{body}") for n, body in enumerate(bodies, 1)]


OLD = _pages(
    HEADER_OLD,
    [
        "Guidance on widgets\nMarch 2099",
        "Contents\n1. Scope 3\n2. Definitions 3\n3. Reporting 4\n4. Records 4\n5. Annex 5",
        "The manufacturer should report serious incidents within 15 days. Widgets are devices.",
        "Records shall be kept for 10 years after the last device was placed on the market. "
        "The summary is written in a way that is",
        "clear to the intended user. Annex I lists examples.",
    ],
)
NEW = _pages(
    HEADER_NEW,
    [
        "Guidance on widgets\nJune 2101 rev.1",
        "Contents\n1. Scope 3\n2. Definitions 3\n3. Reporting 4\n4. Records 4\n5. Annex 5"
        "\n6. New 5",
        "The manufacturer shall report serious incidents within 10 days. Widgets are devices. "
        "Software updates are not changes to the design.",
        "Records shall be kept for 10 years after the last device was placed on the market. "
        "The summary is written in a",
        "way that is clear to the intended user. Annex I lists examples.",
    ],
)


def _by_kind(kind: str) -> list[str]:
    result = compare(OLD, NEW)
    return [change.new_text or change.old_text for change in result.changes if change.kind == kind]


def test_running_headers_and_page_numbers_are_layout_not_content() -> None:
    layout = layout_lines(NEW)
    assert any("mdcg" in key for key in layout)
    assert any(key.startswith("page") for key in layout)
    texts = [unit.text for unit in sentences(NEW)]
    assert not any("Coordination Group" in text for text in texts)
    assert not any(text.startswith("Page ") for text in texts)


def test_a_changed_requirement_is_reported_with_both_pages_and_what_to_check() -> None:
    result = compare(OLD, NEW)
    changed = [change for change in result.changes if change.kind == "modified"]
    assert len(changed) == 1
    change = changed[0]
    assert change.old_text.startswith("The manufacturer should report")
    assert change.new_text.startswith("The manufacturer shall report")
    assert (change.old_page, change.new_page) == (3, 3)
    assert "figures: 15 -> 10" in change.signals
    assert "obligation wording: should -> shall" in change.signals


def test_an_added_sentence_is_reported_with_its_page_and_a_negation_signal() -> None:
    result = compare(OLD, NEW)
    added = [change for change in result.changes if change.kind == "added"]
    assert [change.new_text for change in added] == [
        "Software updates are not changes to the design."
    ]
    assert added[0].new_pages == (3,)
    assert "negation added" in added[0].signals


def test_repagination_cover_labels_and_contents_pages_are_not_changes() -> None:
    result = compare(OLD, NEW)
    assert len(result.changes) == 2  # the changed requirement and the added sentence
    assert result.edition_labels >= 1  # "March 2099" / "June 2101 rev.1"
    assert not _by_kind("removed")


def test_identical_editions_have_no_changes() -> None:
    result = compare(OLD, OLD)
    assert result.changes == ()
    assert result.unchanged == result.old_sentences


def test_a_word_split_by_the_extraction_and_footnote_numbers_are_not_changes() -> None:
    old = [(1, "Software placed on the market shall undergo the regulatory process.26 Done.")]
    new = [(1, "Software placed on the mar ket shall undergo the regulatory process .31 Done.")]
    assert compare(old, new).changes == ()


def test_a_moved_sentence_is_counted_not_reported() -> None:
    old = [(1, "Alpha rules apply here. Beta rules apply there. Gamma closes the list.")]
    new = [(1, "Beta rules apply there. Gamma closes the list. Alpha rules apply here.")]
    result = compare(old, new)
    assert result.changes == ()
    assert result.moved == 1


def test_signals_name_classes_and_references() -> None:
    found = signals("Such software is in class IIa under Rule 11.", "It is class IIb (Rule 11a).")
    assert "classes: IIA -> IIB" in found
    assert "references changed" in found
    assert signals("Same words.", "Same words.") == ()
