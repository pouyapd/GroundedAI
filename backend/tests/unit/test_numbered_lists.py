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

from groundedai.core.text import answer_words, split_sentences
from groundedai.generation.semantic_answer import (
    _carried,
    _whole_list,
    compose_semantic,
    list_intro,
)
from groundedai.retrieval.passages import _forward_length, item_number, next_in_numbered_list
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
