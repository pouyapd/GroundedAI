"""Relevance v4 of the extractive generator: inflections, a graded gate, scoring on the asked
words and carrying what completes a quote. Examples are invented; none is a dataset question."""

from __future__ import annotations

from groundedai.core.config import Settings
from groundedai.generation.extractive import ExtractiveDemoChatModel, extractive_model_name
from groundedai.generation.prompts import ABSTAIN_MARKER
from groundedai.generation.relevance import lemma, question_relevance

V3 = ExtractiveDemoChatModel(matching="prefix", relevance="v3")
V4 = ExtractiveDemoChatModel(matching="prefix", relevance="v4")


def test_v4_is_the_default_and_names_the_generator() -> None:
    assert Settings().extractive_relevance == "v4"
    assert extractive_model_name("prefix", "v4").endswith("-relevance-v4")


def test_irregular_forms_match_their_base_form() -> None:
    assert lemma("paid") == lemma("pay") == lemma("pays")
    assert lemma("written") == lemma("write")
    passages = ["The supplier pays the invoice within 30 days."]
    assert question_relevance("Who paid the invoice?", [], passages, "v3").unmatched == ("paid",)
    assert question_relevance("Who paid the invoice?", [], passages, "v4").unmatched == ()


def test_a_missing_generic_word_no_longer_refuses() -> None:
    # "point" is how the question is worded, not what it asks about.
    source = (
        "Regarding cybersecurity root causes of device problems, the codes available include "
        "code C1007 of the coding annex."
    )
    question = "Which annex code does the guidance point to for cybersecurity root causes?"
    assert V3.compose(question, [("S1", source)]).startswith(ABSTAIN_MARKER)
    reply = V4.compose(question, [("S1", source)])
    assert "C1007" in reply
    assert "[S1]" in reply


def test_a_missing_asked_for_word_still_refuses() -> None:
    # What is asked for ("price") is not in the passage: sharing the other words is not enough.
    source = "The pro tier allows 250,000 requests per day with a burst limit of 100 per second."
    reply = V4.compose("What is the monthly price of the pro tier?", [("S1", source)])
    assert reply.startswith(ABSTAIN_MARKER)
    assert '"price"' in reply


def test_a_missing_part_of_a_compound_still_refuses() -> None:
    source = "A late fee of 25p per day is charged for each overdue adult book."
    reply = V4.compose("How much is the late fee for e-books?", [("S1", source)])
    assert reply.startswith(ABSTAIN_MARKER)


def test_a_missing_identifier_or_acronym_still_refuses() -> None:
    source = "The software bill of materials is described in the instructions for use."
    reply = V4.compose("Must the SBOM be shared with the hospital?", [("S1", source)])
    assert reply.startswith(ABSTAIN_MARKER)
    assert '"sbom"' in reply


def test_more_than_a_third_of_the_asked_words_missing_refuses() -> None:
    source = "Devices are classified according to their intended purpose."
    reply = V4.compose("Is a gym workout app counted as wellness software?", [("S1", source)])
    assert reply.startswith(ABSTAIN_MARKER)


def test_questions_and_fragments_in_the_document_are_not_answers() -> None:
    sources = [
        (
            "S1",
            "When must serious incidents be reported?\nReporting deadlines\n"
            "Serious incidents must be reported within 15 days of awareness.",
        )
    ]
    reply = V4.compose("When must serious incidents be reported?", sources)
    assert reply == "Serious incidents must be reported within 15 days of awareness [S1]."


def test_a_number_in_the_question_helps_pick_the_sentence() -> None:
    sources = [
        ("S1", "The group consulted many stakeholders on generative AI considerations."),
        ("S1", "The group was limited to four primary considerations: governance and testing."),
    ]
    reply = V4.compose("What were the four primary considerations of the group?", sources)
    assert reply.startswith("The group was limited to four primary considerations")


def test_a_single_identifier_outweighs_generic_words() -> None:
    source = (
        "Error codes E01 means grid overvoltage. E07 means fan failure; check that the fan is "
        "not blocked."
    )
    question = "What does error code E07 mean on the inverter?"
    reply = V4.compose(question, [("S1", source)], ["Inverter manual"])
    assert "E07 means fan failure" in reply


def test_the_items_of_a_list_are_carried_with_its_introduction() -> None:
    source = (
        "Within the trend report, manufacturers are to specify:\n"
        "- the methodology used;\n- the observation period;\n- how incidents are managed.\n"
        "Other text follows here about something else entirely."
    )
    reply = V4.compose("What must manufacturers specify in the trend report?", [("S1", source)])
    assert "the observation period" in reply
    assert "how incidents are managed" in reply
    assert "something else" not in reply


def test_a_following_condition_is_carried() -> None:
    source = (
        "Records shall be kept for ten years after the last device was placed on the market. "
        "However, for implantable devices records shall be kept for fifteen years. "
        "Unrelated sentence about labels."
    )
    reply = V4.compose("How long shall records be kept?", [("S1", source)])
    assert "fifteen years" in reply
    assert "labels" not in reply


def test_a_missing_closing_verb_of_a_do_question_refuses() -> None:
    # "Which method does the institute certify?": the relation asked about is the closing verb;
    # passages about methods that never say "certify" do not answer it.
    source = "A body of ongoing work seeks to develop and validate explainable AI methods."
    reply = V4.compose("Which explainable AI method does the institute certify?", [("S1", source)])
    assert reply.startswith(ABSTAIN_MARKER)
    assert '"certify"' in reply
