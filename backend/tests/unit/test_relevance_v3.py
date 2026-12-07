"""Question relevance v3: framing words are not required, identifiers match their prefix."""

from __future__ import annotations

import pytest

from groundedai.core.config import Settings
from groundedai.generation.extractive import ExtractiveDemoChatModel, extractive_model_name
from groundedai.generation.prompts import ABSTAIN_MARKER
from groundedai.generation.relevance import identifier_match, question_relevance

RULE_11 = (
    "Rule 11 applies to software. Software intended to monitor physiological processes is "
    "classified as class IIa, except if "
    "it is intended for monitoring of vital physiological parameters, where the nature of "
    "variations of those parameters is such that it could result in immediate danger to the "
    "patient, in which case it is classified as class IIb."
)


@pytest.mark.parametrize(
    ("question", "passage", "framing_word"),
    [
        (
            "Which class applies to software that monitors vital physiological parameters whose "
            "variations could result in immediate danger to the patient?",
            RULE_11,
            "whose",
        ),
        (
            "Is a hospital information system regarded as a medical device on its own?",
            "Hospital information systems are not in themselves qualified as medical devices.",
            "regard",
        ),
        (
            "How many guests can a member bring per day without paying?",
            "Members may bring two guests per day free of charge; further guests pay 10 euros.",
            "without",
        ),
        (
            "Which decision impacts make software class III?",
            "Decisions with an impact that may cause death make the software class III.",
            "make",
        ),
    ],
)
def test_function_words_and_framing_verbs_are_not_required(
    question: str, passage: str, framing_word: str
) -> None:
    old = question_relevance(question, ["Guidance"], [passage], version="v2")
    new = question_relevance(question, ["Guidance"], [passage], version="v3")
    assert framing_word in old.asked
    assert framing_word not in new.asked
    assert framing_word in new.left_out
    assert framing_word not in new.unmatched


@pytest.mark.parametrize(
    ("question", "passage", "missing"),
    [
        # The case the check was built for: only the late fee for other books is stated.
        (
            "How much is the late fee for e-books at Northgate Library?",
            "The late fee for adult books is 20p per day at Northgate Library.",
            "e",
        ),
        ("Are pets allowed in the makerspace?", "Children are allowed in the makerspace.", "pet"),
        (
            "What fee does a notified body charge to assess class IIa software?",
            "Notified bodies assess the technical documentation of class IIa software.",
            "fee",
        ),
        (
            "What is the minimum password length at AL3?",
            "At AL2 passwords need 8 characters.",
            "al3",
        ),
    ],
)
def test_words_that_name_what_is_asked_still_cause_a_refusal(
    question: str, passage: str, missing: str
) -> None:
    relevance = question_relevance(question, ["Rules"], [passage], version="v3")
    assert missing in relevance.unmatched
    model = ExtractiveDemoChatModel(matching="prefix", relevance="v3")
    assert model.compose(question, [("S1", passage)], ["Rules"]).startswith(ABSTAIN_MARKER)


def test_a_word_matches_an_identifier_made_of_it_and_digits() -> None:
    assert identifier_match("ip", "ip65")
    assert identifier_match("iso", "iso13485")
    assert not identifier_match("al3", "al2")  # a different level, not a form of the word
    assert not identifier_match("ip", "ipad")
    assert not identifier_match("i", "i2")  # one letter is too little to name an identifier
    relevance = question_relevance(
        "What IP rating does the SX-5 have?",
        ["Inverter"],
        ["The SX-5 enclosure is rated IP65 and works from -25 to 60 C."],
        version="v3",
    )
    assert relevance.unmatched == ()
    assert question_relevance(
        "What IP rating does the SX-5 have?",
        ["Inverter"],
        ["The SX-5 enclosure is rated IP65 and works from -25 to 60 C."],
        version="v2",
    ).unmatched == ("ip",)


def test_v3_is_the_default_and_names_the_generator() -> None:
    assert Settings().extractive_relevance == "v3"
    assert extractive_model_name("prefix", "v3").endswith("-relevance-v3")
    assert extractive_model_name("prefix", "v2").endswith("-relevance-v2")


def test_the_extractive_generator_answers_when_only_a_framing_word_is_missing() -> None:
    question = (
        "Which class applies to software that monitors vital physiological parameters whose "
        "variations could result in immediate danger to the patient?"
    )
    old = ExtractiveDemoChatModel(matching="prefix", relevance="v2")
    assert old.compose(question, [("S1", RULE_11)], ["Guidance"]).startswith(ABSTAIN_MARKER)
    new = ExtractiveDemoChatModel(matching="prefix", relevance="v3")
    reply = new.compose(question, [("S1", RULE_11)], ["Guidance"])
    assert not reply.startswith(ABSTAIN_MARKER)
    assert "class IIb" in reply
