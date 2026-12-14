"""Numbered lists, lists of examples and numbered headings (T6 root causes, 2026-12-14).

The release run of December 2026 answered list and procedure questions with the introduction of
a list and without its items. On the development documents the causes were:
- a numbered item on its own line ("take into account:\\n1. Security incidents ...") was split so
  that its number ended the line before ("take into account: 1."): the introduction lost its
  colon, so its items were not carried into the answer;
- the carried items stopped after the first one that ends with a full stop, as numbered items do;
- a statement followed by "This includes for example:" was quoted without the examples.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import ClassVar

import pytest

from groundedai.core.config import Settings
from groundedai.core.text import answer_words, split_sentences
from groundedai.generation.semantic_answer import (
    LIST_MAX_CHARS,
    _candidates,
    _carried,
    _whole_list,
    compose_semantic,
    list_intro,
)
from groundedai.ingestion.chunking import page_at
from groundedai.retrieval.passages import _forward_length, item_number, next_in_numbered_list
from groundedai.retrieval.types import ChunkScores, RetrievedChunk
from groundedai.services import qa_service
from tests.unit.test_semantic_answer import fake_scorer

POST_MARKET = (
    "During the support lifetime of the device, the manufacturer should put in place a process "
    "to gather\npost-market information with respect to the security of the device. This process"
    "\nshould take into account:\n1. Security incidents directly related to medical device "
    "software\n2. Security Vulnerabilities that are related to the medical device hardware and "
    "the 3rd\nparty software used with the medical device.\n3. Changes in the threat landscape."
    "\nThe manufacturer should act on what it finds."
)


def test_a_numbered_item_on_its_own_line_is_its_own_sentence() -> None:
    assert split_sentences(POST_MARKET)[1:5] == [
        "This process should take into account:",
        "1. Security incidents directly related to medical device software",
        "2. Security Vulnerabilities that are related to the medical device hardware and the 3rd "
        "party software used with the medical device.",
        "3. Changes in the threat landscape.",
    ]


def test_a_number_after_a_reference_word_stays_in_the_sentence() -> None:
    text = "The requirements are set out in Article\n10. The manufacturer shall comply."
    assert split_sentences(text)[0] == "The requirements are set out in Article 10."


def test_the_whole_numbered_list_is_carried_with_its_introduction() -> None:
    sentences = split_sentences(POST_MARKET)
    assert _carried(sentences, 1) == [2, 3, 4]
    assert list_intro(sentences, 4) == (1,)
    assert _whole_list(sentences, 4, (1,)) == [2, 3, 4]


def test_numbers_out_of_sequence_are_not_a_list() -> None:
    assert next_in_numbered_list("1. First item", "2. Second item")
    assert next_in_numbered_list("The list:", "1. First item")
    assert not next_in_numbered_list("Running text ends here.", "5. Post-market surveillance")
    assert not next_in_numbered_list("2. Second item", "4. A heading further on")
    assert item_number("12. Annex IV") == 12
    assert item_number("Decision step 3: if the software ...") == 3
    assert item_number("2.5 mm is the size.") is None


def test_a_passage_cut_after_the_introduction_is_completed_with_all_items() -> None:
    rest = (
        "1. Security incidents directly related to medical device software\n2. Security "
        "vulnerabilities of the device.\n3. Changes in the threat landscape.\nOther text follows."
    )
    added = rest[: _forward_length("This process should take into account:", rest)]
    assert added.endswith("3. Changes in the threat landscape.")


def test_a_statement_is_quoted_with_the_examples_it_introduces() -> None:
    text = (
        "Changes concerning the manufacturing process should generally not be considered changes "
        "in the design.\nThis includes for example:\n• changes of the manufacturer name;\n"
        "• relocation or addition of new manufacturing sites;\n• changes of suppliers.\n"
        "Other text follows here."
    )
    sentences = split_sentences(text)
    assert _carried(sentences, 0) == [1, 2, 3, 4]


def test_a_list_question_gets_every_numbered_item() -> None:
    scorer = fake_scorer({"take into account": {"should take into account": 3.0}})
    answer = compose_semantic(
        "What should the post-market security process take into account?",
        [("S1", POST_MARKET)],
        [],
        scorer,
        min_answer_score=0.5,
    )
    assert "Security incidents directly related" in answer.text
    assert "Changes in the threat landscape" in answer.text


def test_a_numbered_heading_is_too_short_to_be_an_answer() -> None:
    assert answer_words("5. Meals and daily allowance") == 4
    assert answer_words("4.2 Changes not concerning the design") == 5
    assert answer_words("30 days is the time limit.") == 6


# --- iteration 2: where a list ends, footnotes inside it, and steps -------------------------


def test_a_list_ends_where_a_new_statement_introduces_another_list() -> None:
    # Every item ends with ";", so the old walk ran on into the next paragraph and its list and
    # spent the size budget there, losing the first items (dev-v5 c003).
    text = (
        "Data gathered from the PMS system must be used to actively update:\n"
        "• the clinical evaluation;\n• the benefit-risk determination;\n"
        "• the design information, the instructions for use and the labelling;\n"
        "Handling of incidents shall be carried out conforming to the methods, with regards to:\n"
        "• Assess the need for reporting;\n• Enhancing security capabilities;"
    )
    sentences = split_sentences(text)
    assert _whole_list(sentences, 3, (0,)) == [1, 2, 3]


def test_the_footnotes_of_a_page_inside_a_list_are_stepped_over() -> None:
    text = (
        "Key concepts are the following:\n• Confidentiality of information at rest and in "
        "transit\n\n2 Article 2 (23) of Regulation (EU) 2017/745\n3 There is a need to "
        "distinguish networks\n\n• Integrity, which is necessary to ensure accuracy\n"
        "• Availability of the processes, devices, data, and connected systems"
    )
    sentences = split_sentences(text)
    assert [sentences[i][:12] for i in _whole_list(sentences, 1, (0,))] == [
        "• Confidenti",
        "• Integrity,",
        "• Availabili",
    ]


def test_a_passage_ending_in_footnotes_inside_a_list_is_completed() -> None:
    text = "Key concepts are the following:\n• Confidentiality of information\n\n2 Article 2 (23)"
    rest = "• Integrity of information\n• Availability of systems.\nThe text goes on."
    assert rest[: _forward_length(text, rest)].endswith("• Availability of systems.")


def test_numbered_steps_are_one_procedure() -> None:
    text = (
        "Decision step 1: if the product is software, proceed to decision step 2.\n"
        "Decision step 2: if the product is an accessory, it is part of that device. If it is "
        "not, proceed to decision step 3.\nDecision step 3: if the software performs an action "
        "on data, proceed to step 4.\nOther text."
    )
    sentences = split_sentences(text)
    assert _whole_list(sentences, 0, ()) == [0, 1, 2, 3]


# --- iteration 3: lists across pages, long procedures, referring introductions --------------


def _row(index: int, text: str, start: int, page: int) -> SimpleNamespace:
    return SimpleNamespace(
        id=f"d:{index}",
        document_id="d",
        chunk_index=index,
        text=text,
        char_start=start,
        char_end=start + len(text),
        page_start=page,
        page_end=page,
        page_breaks=None,
    )


class _Chunks:
    """ChunkRepository.neighbours over a fixed list: the chunks before and after each key."""

    rows: ClassVar[list[SimpleNamespace]] = []

    def __init__(self, session: object) -> None:
        pass

    def neighbours(self, keys: list[tuple[str, int]]) -> dict[tuple[str, int], SimpleNamespace]:
        wanted = {index + step for _, index in keys for step in (-1, 1)}
        return {("d", row.chunk_index): row for row in self.rows if row.chunk_index in wanted}


def test_a_list_cut_by_the_footnotes_of_a_page_is_completed_from_the_next_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # dev-v5 c001: the list starts on page 8, the page's footnotes are a chunk of their own,
    # and the next items are the first chunk of page 9.
    texts = [
        "Key concepts involved in IT security for medical devices are the following:\n"
        "• Confidentiality of information at rest and in transit",
        "2 Article 2 (23) of Regulation (EU) 2017/745\n3 There is a need to distinguish networks",
        "• Integrity, which is necessary to ensure information authenticity\n"
        "• Availability of the processes, devices, data, and connected systems.\n"
        "The Medical Devices Regulations set out further requirements.",
    ]
    rows, start = [], 0
    for index, (text, page) in enumerate(zip(texts, (8, 8, 9), strict=True)):
        rows.append(_row(index, text, start, page))
        start += len(text) + 2
    _Chunks.rows = rows
    monkeypatch.setattr(qa_service, "ChunkRepository", _Chunks)
    first = rows[0]
    chunk = RetrievedChunk(
        first.id, "d", "Guide", 0, first.text, first.char_start, first.char_end, 8, 8,
        ChunkScores(),
    )  # fmt: skip
    (passage,) = qa_service.complete_passages(None, [chunk])  # type: ignore[arg-type]
    assert passage.text.index("Confidentiality") < passage.text.index("Integrity")
    assert passage.text.rstrip().endswith("connected systems.")  # the next paragraph stays out
    assert (passage.page_start, passage.page_end) == (8, 9)
    assert page_at(passage.text.index("Integrity"), 8, 9, passage.page_breaks) == 9


def test_a_passage_ending_on_a_numbered_item_takes_the_next_items_only() -> None:
    # dev v015: the chunk ends on "2. ... device." and item 3 opens the next chunk.
    text = "This process should take into account:\n1. Security incidents\n2. Vulnerabilities.\n"
    rest = (
        "3. Changes in the threat landscape, including interoperability aspects.\n"
        "The manufacturer should evaluate the information. Measures may include:\n• Quick fixes"
    )
    assert rest[: _forward_length(text, rest)].endswith("interoperability aspects.")


def test_a_list_number_alone_at_the_start_joins_its_item() -> None:
    assert split_sentences("3. Changes in the threat landscape, including more")[0].startswith(
        "3. Changes"
    )


STEPS = "\n".join(
    f"Decision step {n}: if the product meets condition number {n} of the guidance, which is "
    f"explained at length in the section that follows on the qualification of software, then "
    f"proceed to decision step {n + 1}; otherwise it is not covered by this guidance."
    for n in range(1, 6)
)


def test_a_procedure_longer_than_700_characters_keeps_every_step() -> None:
    sentences = split_sentences(STEPS)
    assert len(STEPS) > 700
    assert [item_number(sentences[i]) for i in _whole_list(sentences, 0, ())] == [1, 2, 3, 4, 5]


def test_the_list_limit_is_a_setting_and_still_bounds_the_quote() -> None:
    sentences = split_sentences(STEPS)
    assert len(_whole_list(sentences, 0, (), limit=700)) < 5
    assert Settings(_env_file=None).answer_list_max_chars == LIST_MAX_CHARS == 1700


def test_a_procedure_over_two_pages_is_answered_whole() -> None:
    page_two = STEPS.replace("Decision step 4", "\n\n17 A footnote at the foot of the page.\n\n"
                             "Decision step 4")  # fmt: skip
    scorer = fake_scorer({"decision steps": {"decision step 1": 3.0}})
    answer = compose_semantic(
        "What are the decision steps?", [("S1", page_two)], [], scorer, min_answer_score=0.5
    )
    for n in range(1, 6):
        assert f"Decision step {n}:" in answer.text
    assert "A footnote" not in answer.text


def test_a_list_that_refers_back_is_scored_with_what_it_refers_to() -> None:
    # dev-v5 c004: "For security, a similar approach can be taken:" names its subject only with
    # the sentence before ("... in the following order of priority:").
    text = (
        "Where there is an impact on safety, manufacturers shall select the risk control "
        "solution, in the following order of priority:\na) Eliminate risks through safe design;"
        "\nb) Provide information for safety.\nFor security, a similar approach can be taken:\n"
        "a) Eliminate security risks through secure design and manufacture;\n"
        "b) Provide information for security.\nWhen determining security capabilities, the "
        "manufacturer should demonstrate them."
    )
    by_index = {c.index: c.scored_text for c in _candidates([split_sentences(text)], [])}
    assert by_index[1].startswith("Where there is an impact on safety")
    assert "order of priority" in by_index[1]
    assert "secure design" in by_index[1]
    assert by_index[2].startswith("When determining")  # other sentences are scored alone


def test_a_passage_ending_inside_a_step_is_completed_with_the_next_steps() -> None:
    # dev-v5 c014: the chunk ends with the second sentence of step 2.
    text = (
        "Decision step 1: if the product is software, proceed to decision step 2.\n"
        "Decision step 2: if the product is an accessory, it is part of that device. If it is "
        "not, proceed to decision step 3.\n"
    )
    rest = (
        "Decision step 3: if the software performs an action on data, proceed to step 4.\n"
        "Decision step 4: is the action for the benefit of individual patients?\n"
        "Examples of software which are not considered are those for population data.\n\n"
        "3.4. Qualification criteria\nMDSW fulfilling the definition falls under the IVDR."
    )
    added = rest[: _forward_length(text, rest)]
    assert added.endswith("individual patients?")


def test_items_after_a_semicolon_and_the_footnotes_of_a_page_are_carried() -> None:
    # dev-v5 c004: "a) ...;" ends page 18; b) and c) follow the footnote on page 19.
    text = (
        "For security, a similar approach can be taken:\na) Eliminate or reduce security risks "
        "through secure design and manufacture;\n\n12 Annex I section 4 of the Regulations.\n\n"
        "b) Where appropriate, take adequate protection measures, including security "
        "notifications;\nc) Provide information for security.\nWhen determining security "
        "capabilities, the manufacturer should demonstrate them."
    )
    sentences = split_sentences(text)
    carried = [sentences[i] for i in _carried(sentences, 0)]
    assert carried == [sentences[2]]
    assert "security notifications" in carried[0]
    assert "Provide information for security" in carried[0]


def test_a_list_is_collected_backwards_across_the_footnotes_of_a_page() -> None:
    text = (
        "Key concepts are the following:\n• Confidentiality of information at rest\n\n"
        "2 Article 2 (23) of Regulation (EU) 2017/745\n3 There is a need to distinguish\n\n"
        "• Integrity, which is necessary to ensure accuracy\n"
        "• Availability of the processes, devices, data, and connected systems."
    )
    sentences = split_sentences(text)
    assert [sentences[i][:6] for i in _whole_list(sentences, 4, (0,))] == [
        "• Conf",
        "• Inte",
        "• Avai",
    ]
