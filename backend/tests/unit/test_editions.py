"""Edition comparison: what changed between two editions, on which pages, and what to check."""

from __future__ import annotations

from groundedai.comparison.editions import compare, layout_lines, sentences
from groundedai.comparison.wording import signals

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


def _random_edition(seed: int, sentences: int) -> list[tuple[int | None, str]]:
    import random

    rng = random.Random(seed)  # noqa: S311 - test data, not security
    vocabulary = [f"term{i}" for i in range(4000)]
    text = " ".join(
        " ".join(rng.choice(vocabulary) for _ in range(12)).capitalize() + "."
        for _ in range(sentences)
    )
    return [(1, text)]


def test_two_unrelated_editions_are_reported_as_changed_not_as_cover_labels() -> None:
    # Found while measuring SEC-001: every short first-page sentence whose words occurred on
    # the other edition's opening pages was dropped as a "cover label", so two unrelated
    # documents compared as identical.
    result = compare(_random_edition(1, 300), _random_edition(2, 300))
    assert result.counts()["added"] > 0
    assert result.counts()["removed"] > 0
    assert result.edition_labels == 0


def test_a_large_comparison_stays_cheap() -> None:
    # SEC-001: pairing every sentence with every other made two 2,000-sentence editions take
    # 44 s and about 1 GB. Large blocks are now paired within a window, with a time budget.
    import time

    started = time.perf_counter()
    result = compare(_random_edition(1, 3000), _random_edition(2, 3000))
    assert time.perf_counter() - started < 8.0
    assert result.changes


def test_editions_longer_than_the_limit_are_refused() -> None:
    import pytest

    from groundedai.comparison.editions import MAX_SENTENCES, ComparisonTooLarge

    with pytest.raises(ComparisonTooLarge):
        compare(_random_edition(1, MAX_SENTENCES + 1), _random_edition(2, 5))


def test_a_figure_changed_in_the_body_is_reported_not_taken_for_an_edition_label() -> None:
    # QA-001 (Critical): a change made only of digits was treated as an edition label anywhere.
    old = [(1, "Guidance on widgets. March 2099."), (3, "Report serious incidents within 15 days.")]
    new = [(1, "Guidance on widgets. June 2101."), (3, "Report serious incidents within 10 days.")]
    changes = compare(old, new).changes
    assert [(change.kind, change.new_pages) for change in changes] == [("modified", (3,))]
    assert "figures: 15 -> 10" in changes[0].signals


def test_figures_written_as_words_are_figures() -> None:
    assert "figures: 15 -> 10" in signals("within fifteen days", "within ten days")
    assert signals("within fifteen days", "within 15 days") == ()


def test_a_number_only_table_row_is_content() -> None:
    # QA-002: lines without letters (table rows) were dropped before the comparison.
    body = "Table 1 lists the limits for each class of device."
    changes = compare([(3, body + "\n110 32 45")], [(3, body + "\n55 32 45")]).changes
    assert len(changes) == 1
    assert "figures: 110 -> 55" in changes[0].signals


def test_a_page_of_limits_is_not_taken_for_a_contents_page() -> None:
    # QA-002: a page whose lines end in figures looked like a table of contents.
    values = zip("ABCDEF", (10, 20, 30, 40, 50, 60), strict=True)
    limits = "\n".join(f"Limit for substance {name} is {value}" for name, value in values)
    changed = limits.replace("is 30", "is 35")
    changes = compare([(4, limits)], [(4, changed)]).changes
    assert len(changes) == 1
    assert "figures: 30 -> 35" in changes[0].signals


def test_a_sentence_repeated_in_the_body_is_not_removed_as_layout() -> None:
    # QA-002: any short line seen on most pages was removed, wherever it was on the page.
    lines = [
        "Header line",
        "Intro {n} text here.",
        "More {n} text.",
        "Still more {n} text.",
        "The device shall be labelled.",
        "Even more {n} content.",
        "Again {n} content.",
        "Last {n} line.",
        "Footer line",
    ]
    pages = [(n, "\n".join(line.format(n=n) for line in lines)) for n in range(1, 6)]
    texts = [unit.text for unit in sentences(pages)]
    assert texts.count("The device shall be labelled.") == 5
    assert not any("Header line" in text or "Footer line" in text for text in texts)


def test_renumbered_footnotes_are_listed_apart_from_real_figure_changes() -> None:
    # Unhiding number-only changes (QA-001) surfaced renumbered footnote markers as changes.
    old = [
        (3, "The device shall be labelled 17. Report incidents within 15 days."),
        (3, "17 Labels are described in Annex I."),
    ]
    new = [
        (3, "The device shall be labelled 22. Report incidents within 10 days."),
        (3, "22 Labels are described in Annex I."),
    ]
    kinds = sorted((change.kind, change.new_text) for change in compare(old, new).changes)
    assert kinds == [
        ("footnote_number", "22 Labels are described in Annex I."),
        ("footnote_number", "The device shall be labelled 22."),
        ("modified", "Report incidents within 10 days."),
    ]


def test_a_limit_at_the_end_of_a_sentence_is_not_a_footnote() -> None:
    old = [(3, "The limit is 30. Other text follows here.")]
    new = [(3, "The limit is 35. Other text follows here.")]
    assert [change.kind for change in compare(old, new).changes] == ["modified"]


def test_superscript_markers_are_not_changes_and_never_hide_a_figure() -> None:
    # PDFium marks footnote references as superscripts. A marker that is renumbered is not a
    # change; a plain figure next to one is always compared ("2027¹" is the year 2027).
    old = [
        (4, "Legacy devices may be placed on the market until 31 December 2027¹."),
        (4, "The regulations¹² apply to every device."),
    ]
    new = [
        (4, "Legacy devices may be placed on the market until 31 December 2028²."),
        (4, "The regulations¹⁴ apply to every device."),
    ]
    changes = compare(old, new).changes
    assert [change.kind for change in changes] == ["modified"]
    assert changes[0].signals == ("figures: 2027 -> 2028",)


def test_a_footnote_body_under_a_table_is_its_own_sentence() -> None:
    # Regression (MDCG 2019-11, 2019 p27 / Rev.1 p34): the renumbered footnote body "34 Annex
    # III ..." was read as part of the table heading above it and reported as a figure change.
    old = [
        (26, "The classification is set out in the MDR³⁴ and the table."),
        (27, "Table 1: Classification Guidance on Rule 11\n34 Annex III and IV are not relevant."),
    ]
    new = [
        (33, "The classification is set out in the MDR³⁷ and the table."),
        (34, "Table 1: Classification Guidance on Rule 11\n37 Annex III and IV are not relevant."),
    ]
    kinds = [(change.kind, change.new_text) for change in compare(old, new).changes]
    assert kinds == [("footnote_number", "37 Annex III and IV are not relevant.")]


# --- passages that moved, were split or abbreviated (2026-12-10) -----------------------------


def _filler(n: int) -> str:
    return f"Clause {n} describes the widget of series {n} and its storage in room {n}."


def test_footnotes_between_two_pages_do_not_cut_the_sentence() -> None:
    old = [(1, "Widgets are devices¹ that shall be stored in a dry and\n1\nArticle 2 of the rule."),
           (2, "dark place for at most 15 days. They are then destroyed.")]  # fmt: skip
    new = [(1, "Widgets are devices¹ that shall be stored in a dry and dark place for at most 10 "
               "days. They are then destroyed.\n1\nArticle 2 of the rule.")]  # fmt: skip
    result = compare(old, new)
    assert [change.kind for change in result.changes] == ["modified"]
    change = result.changes[0]
    assert change.old_text.endswith("for at most 15 days.")
    assert "Article 2" not in change.old_text
    assert change.old_pages == (1, 2)  # the sentence runs over both pages
    assert "figures: 15 -> 10" in change.signals


def test_a_passage_that_moved_and_changed_is_one_change() -> None:
    limit = "Reports of serious incidents shall reach the competent authority within {} days."
    filler = [_filler(n) for n in range(12)]
    old = [(1, " ".join([limit.format(15), *filler]))]
    new = [(1, " ".join([*filler, limit.format(10)]))]
    result = compare(old, new)
    assert [change.kind for change in result.changes] == ["modified"]
    assert "figures: 15 -> 10" in result.changes[0].signals


def test_a_sentence_joined_to_another_is_not_a_change_but_a_deleted_repeat_is() -> None:
    sentence = "The manufacturer shall keep the technical file for ten years"
    old = [(1, f"{sentence}. {_filler(1)}")]
    joined = [(1, f"{sentence}; {_filler(1)}")]
    assert not [c for c in compare(old, joined).changes if sentence in c.old_text + c.new_text]
    twice = [(1, f"{sentence}. {_filler(1)} {sentence}. {_filler(2)}")]
    once = [(1, f"{sentence}. {_filler(1)} {_filler(2)}")]
    removed = [c for c in compare(twice, once).changes if c.kind == "removed"]
    assert len(removed) == 1


def test_a_term_written_as_its_abbreviation_is_listed_apart_unless_more_changed() -> None:
    intro = "Medical Device Software (MDSW) is software with a medical purpose of its own."
    old = [(1, f"{intro} The medical device software shall be checked every 12 months. "
               "The medical device software is listed in the register of widgets.")]  # fmt: skip
    new = [(1, f"{intro} The MDSW shall be checked every 6 months. "
               "The MDSW is listed in the register of widgets.")]  # fmt: skip
    result = compare(old, new)
    assert sorted(change.kind for change in result.changes) == ["abbreviation", "modified"]
    changed = next(change for change in result.changes if change.kind == "modified")
    assert "figures: 12 -> 6" in changed.signals


def test_a_cover_line_that_gains_the_document_number_is_an_edition_label() -> None:
    # Found in the browser on MDCG 2019-11: the cover line "... IVDR October 2019" became
    # "1 MDCG 2019-11 Rev.1 Guidance ... IVDR" and led the "Check first" list as "figures:
    # 2019 -> 1". Its new words are all on the earlier edition's title page.
    title = "Guidance on Qualification and Classification of Software"
    old = [(1, f"MDCG 2019-11\n{title} October 2019"), (3, "Software is a device.")]
    new = [(1, f"1 MDCG 2019-11 Rev.1 {title}"), (3, "Software is a device.")]
    result = compare(old, new)
    assert result.changes == ()
    assert result.edition_labels >= 1


def test_a_changed_title_on_the_cover_is_still_a_change() -> None:
    old = [(1, "Guidance on widgets. March 2099."), (3, "Widgets are devices.")]
    new = [(1, "Guidance on gadgets. June 2101 rev.1"), (3, "Widgets are devices.")]
    changes = compare(old, new).changes
    assert len(changes) == 1
    assert "gadgets" in (changes[0].new_text or "")


# --- short fragments and section numbers (2026-12-14, T11 on development pairs) --------------


def test_a_short_label_cut_differently_at_the_same_place_is_not_reported() -> None:
    # Root cause of most layout noise: a figure label or heading under MOVED_MIN_WORDS words
    # that the other edition reads into a neighbouring sentence was reported as removed.
    old = [(1, "Change of the design?\n\nPurpose?\n\nThe manufacturer decides.")]
    new = [(1, "Change of the design Purpose?\n\nThe manufacturer decides.")]
    assert "Purpose?" in [unit.text for unit in sentences(old)]
    assert "Purpose?" not in [unit.text for unit in sentences(new)]
    result = compare(old, new)
    assert [c for c in result.changes if c.kind in ("added", "removed")] == []


def test_a_changed_short_table_cell_is_still_reported() -> None:
    old = [(1, "Device class\nClass I\nRule applies.\nApplicable\nNot applicable\nNo")]
    new = [(1, "Device class\nClass I\nRule applies.\nApplicable\nNot applicable\nYes")]
    kinds = {(c.kind, c.old_text, c.new_text) for c in compare(old, new).changes}
    assert any(
        "No" in (old_text, new_text) or "Yes" in (old_text, new_text)
        for _, old_text, new_text in kinds
    )


def test_a_short_fragment_with_a_figure_is_always_reported() -> None:
    # The same words stand next to it in the other edition, but a fragment with digits is
    # never taken for a different cut: a changed figure must not disappear.
    old = [(1, "The period is set below. 15 days. Report to the authority.")]
    new = [(1, "The period is set below. Report to the authority. See 15 days and 15 days.")]
    assert "15 days." in [unit.text for unit in sentences(old)]
    removed = [c.old_text for c in compare(old, new).changes if c.kind == "removed"]
    assert removed == ["15 days."]


def test_a_section_number_on_its_own_line_joins_its_heading() -> None:
    units = sentences([(1, "11.\nAnnex III - Usability\n\nText follows.")])
    assert units[0].text == "11. Annex III - Usability"


def test_a_heading_that_lost_its_number_is_listed_apart_as_numbering() -> None:
    body = "The examples below are given for guidance only."
    old = [(1, f"Scope of the guidance applies.\n11.\nAnnex III - Usability\n{body}")]
    new = [(1, f"Scope of the guidance applies.\nAnnex III - Usability\n{body}")]
    changes = compare(old, new).changes
    assert [(c.kind, c.old_text, c.new_text) for c in changes] == [
        ("numbering", "11. Annex III - Usability", "Annex III - Usability")
    ]
    assert compare(old, new).counts()["numbering"] == 1


def test_a_changed_number_inside_a_heading_is_a_change() -> None:
    old = [(1, "Intro text is here.\n3.2 Reporting within 15 days\nMore text.")]
    new = [(1, "Intro text is here.\n3.2 Reporting within 10 days\nMore text.")]
    assert [c.kind for c in compare(old, new).changes] == ["modified"]
