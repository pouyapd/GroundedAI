from groundedai.core.text import (
    clean_extracted_text,
    content_tokens,
    extract_numbers,
    find_normalized_span,
    light_stem,
    split_sentences,
    tokenize,
)


def test_tokenize_lowercases_and_drops_punctuation() -> None:
    assert tokenize("Hello, World! E07_x") == ["hello", "world", "e07", "x"]


def test_light_stem_is_consistent_for_plurals_and_verbs() -> None:
    assert light_stem("limits") == light_stem("limit") == "limit"
    assert light_stem("policies") == "policy"
    assert light_stem("booking") == "book"
    assert light_stem("class") == "class"  # 'ss' endings are kept
    assert light_stem("2025") == "2025"


def test_content_tokens_remove_stopwords() -> None:
    assert content_tokens("What is the hotel limit for the night?") == ["hotel", "limit", "night"]


def test_split_sentences_keeps_numbers_and_codes() -> None:
    text = "E07 means fan failure. E09 means over-temperature.\n\nNew paragraph here."
    assert split_sentences(text) == [
        "E07 means fan failure.",
        "E09 means over-temperature.",
        "New paragraph here.",
    ]


def test_a_heading_line_is_not_part_of_the_next_sentence() -> None:
    # PDF text keeps a section heading on its own line, without punctuation.
    text = (
        "Tickets\nA single adult ticket from Kessport to Mirrow costs 14 euros. Children under 5"
        " travel free.\nLuggage and pets\nEach passenger may bring two bags."
    )
    assert split_sentences(text) == [
        "Tickets",
        "A single adult ticket from Kessport to Mirrow costs 14 euros.",
        "Children under 5 travel free.",
        "Luggage and pets",
        "Each passenger may bring two bags.",
    ]


def test_a_wrapped_line_stays_in_its_sentence() -> None:
    text = (
        "Harbourline Ferries runs passenger boats between Kessport and the island of\n"
        "Mirrow. Bicycles cost 6 euros\nper trip. Members over 65 ride\nFree on Sundays."
    )
    assert split_sentences(text) == [
        "Harbourline Ferries runs passenger boats between Kessport and the island of Mirrow.",
        "Bicycles cost 6 euros per trip.",
        "Members over 65 ride Free on Sundays.",
    ]


def test_extract_numbers_normalises_thousands() -> None:
    assert extract_numbers("10,000 requests and €0.30 per km, 2.5 MB") == ["10000", "0.30", "2.5"]


def test_extract_numbers_ignores_digits_inside_words() -> None:
    assert extract_numbers("Error E07 on SX5 with [S1]") == []


def test_clean_extracted_text_removes_control_characters() -> None:
    assert clean_extracted_text("a\x00b\r\nc\t\td\n\n\n\ne") == "ab\nc d\n\ne"


def test_find_normalized_span_ignores_case_and_whitespace() -> None:
    haystack = "Intro.\nThe DC input\n voltage range is 150 to 850 V. Next."
    span = find_normalized_span(haystack, "the dc input voltage range is 150 to 850 v.")
    assert span is not None
    start, end = span
    assert haystack[start:end].startswith("The DC input")
    assert haystack[start:end].endswith("850 V.")


def test_find_normalized_span_returns_none_when_absent() -> None:
    assert find_normalized_span("abc", "xyz") is None
    assert find_normalized_span("abc", "   ") is None


def test_abbreviations_do_not_end_a_sentence() -> None:
    # Regression (MDCG 2020-3 dev question d008): the quote stopped at "i.e" and lost the date.
    text = "Not after the date of application, i.e. 26 May 2021. See e.g. Annex I. Next one."
    assert split_sentences(text) == [
        "Not after the date of application, i.e. 26 May 2021.",
        "See e.g. Annex I.",
        "Next one.",
    ]


def test_a_short_list_item_is_one_unit_and_ends_before_running_text() -> None:
    # Regression (d004): "Part 4-1: Secure product development ..." was quoted without the
    # standard it belongs to.
    text = (
        "Standards:\n"
        "• IEC 62443-4-1 Security for control systems. Part 4-1: Secure development.\n"
        "• IEC 62443-4-2 Security. Part 4-2: Technical requirements.\n"
        "The list is not exhaustive. It is updated."
    )
    assert split_sentences(text) == [
        "Standards:",
        "• IEC 62443-4-1 Security for control systems. Part 4-1: Secure development.",
        "• IEC 62443-4-2 Security. Part 4-2: Technical requirements.",
        "The list is not exhaustive.",
        "It is updated.",
    ]


def test_a_numbered_heading_is_split_from_the_text_around_it() -> None:
    # Regression (dev d011, d060): "4.1 General" and "d) Communication Systems" were quoted as
    # the start of an answer sentence.
    assert split_sentences(
        "4.1 General\nIn order to benefit from the transition, legacy devices may not change."
    ) == ["4.1 General", "In order to benefit from the transition, legacy devices may not change."]
    assert split_sentences(
        "It will be published at https://example.eu/guidance\nd) Communication Systems\n"
        "The healthcare sector uses communication systems."
    ) == [
        "It will be published at https://example.eu/guidance",
        "d) Communication Systems",
        "The healthcare sector uses communication systems.",
    ]


def test_a_reference_at_the_end_of_a_line_keeps_its_number() -> None:
    text = "As set out in Article\n7 of MDR, claims are supported by clinical evidence."
    assert split_sentences(text) == [
        "As set out in Article 7 of MDR, claims are supported by clinical evidence."
    ]
    text = "Devices are classified under Annex\nVIII of the Regulation."
    assert split_sentences(text) == ["Devices are classified under Annex VIII of the Regulation."]
    # A heading that happens to end in such a word is still a heading.
    assert split_sentences("Scope of the Regulation\nManufacturers keep records.") == [
        "Scope of the Regulation",
        "Manufacturers keep records.",
    ]
