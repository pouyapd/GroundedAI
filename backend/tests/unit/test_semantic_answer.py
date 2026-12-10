"""Relevance v5: sentences chosen by meaning (the cross-encoder is replaced by a fake)."""

from __future__ import annotations

from collections.abc import Sequence

from groundedai.core.text import abbreviations
from groundedai.generation.extractive import ExtractiveDemoChatModel
from groundedai.generation.prompts import ABSTAIN_MARKER
from groundedai.generation.semantic_answer import (
    compose_semantic,
    list_intro,
    other_act,
    question_parts,
    unnamed_subject,
    words_as_asked,
)


def fake_scorer(pairs: dict[str, dict[str, float]]):  # type: ignore[no-untyped-def]
    """Scores (question part, sentence) by a keyword of the part and a keyword of the sentence;
    everything else scores -5 (a probability near 0)."""

    def score(question: str, sentences: Sequence[str]) -> list[float]:
        out = []
        for sentence in sentences:
            value = -5.0
            for q_key, by_sentence in pairs.items():
                if q_key in question.lower():
                    for s_key, logit in by_sentence.items():
                        if s_key in sentence.lower():
                            value = max(value, logit)
            out.append(value)
        return out

    return score


INTEGRATOR = (
    "S1",
    "The integrator is contracted either by the manufacturer or the operator. "
    "The main responsibility of the integrator is the installation and configuration of the "
    "system. Integration projects vary in size and duration.",
)
TELEMEDICINE = (
    "S2",
    "Telemedicine that solely transfers and displays information for monitoring purposes "
    "without interpreting data does not qualify as a medical device.",
)


def test_a_paraphrased_question_is_answered_by_meaning() -> None:
    # Regression (dev d027): v4 refused because "relays" and "shows" are not in the passage.
    scorer = fake_scorer({"relays": {"solely transfers": 3.0}})
    answer = compose_semantic(
        "Is a remote-care platform that only relays and shows patient readings a medical device?",
        [TELEMEDICINE],
        [],
        scorer,
        min_answer_score=0.5,
    ).text
    assert answer.startswith("Telemedicine that solely transfers")
    assert answer.endswith("[S2].")


def test_each_part_of_a_two_part_question_gets_its_own_sentence() -> None:
    # Regression (dev d039): the answer covered only one part.
    scorer = fake_scorer(
        {"contract": {"contracted either": 2.5}, "responsibility": {"main responsibility": 2.0}}
    )
    answer = compose_semantic(
        "Under MDCG 2019-16, who can contract the integrator, and what is the integrator's main "
        "responsibility?",
        [INTEGRATOR],
        [],
        scorer,
        min_answer_score=0.5,
    ).text
    assert "contracted either by the manufacturer or the operator" in answer
    assert "installation and configuration" in answer
    assert "vary in size" not in answer


def test_no_sentence_scoring_high_enough_is_a_refusal() -> None:
    answer = compose_semantic(
        "What is the annual fee?", [INTEGRATOR], [], fake_scorer({}), min_answer_score=0.5
    ).text
    assert answer.startswith(ABSTAIN_MARKER)


def test_a_code_the_passages_do_not_name_is_refused_whatever_the_score() -> None:
    passage = ("S1", "Code C1007 refers to a software security vulnerability in Annex C.")
    scorer = fake_scorer({"code": {"code": 4.0}})
    answer = compose_semantic(
        "What does code C2009 refer to?", [passage], [], scorer, min_answer_score=0.5
    ).text
    assert answer.startswith(ABSTAIN_MARKER)
    assert '"c2009"' in answer


def test_a_qualifying_sentence_is_quoted_with_the_answer() -> None:
    # Regression (dev d032): the condition after the answer sentence was left out.
    passage = (
        "S1",
        "The manufacturer may provide periodic summary reports instead of individual reports. "
        "This, however, is permissible only when the competent authority has agreed. "
        "Reports are sent electronically.",
    )
    scorer = fake_scorer({"summary": {"periodic summary": 3.0}})
    answer = compose_semantic(
        "Can a manufacturer use periodic summary reports?",
        [passage],
        [],
        scorer,
        min_answer_score=0.5,
    ).text
    assert "permissible only when the competent authority has agreed" in answer
    assert "electronically" not in answer


def test_question_parts_keep_the_context_of_the_question() -> None:
    assert question_parts("Under MDCG 2020-3, can X happen, and what can it provide instead?") == [
        "Under MDCG 2020-3, can X happen?",
        "Under MDCG 2020-3, what can it provide instead?",
    ]
    assert question_parts("Which apps track sleep and heart rate?") == [
        "Which apps track sleep and heart rate?"
    ]


def test_the_chat_model_uses_the_scorer_for_v5() -> None:
    model = ExtractiveDemoChatModel(
        relevance="v5", scorer=fake_scorer({"responsibility": {"main responsibility": 2.0}})
    )
    answer = model.compose("What is the integrator's main responsibility?", [INTEGRATOR])
    assert answer.startswith("The main responsibility of the integrator")


def test_a_title_line_does_not_outrank_a_sentence_that_answers() -> None:
    # Regression (dev d021, d040): the cover-page title scored as "on topic" and was quoted.
    passage = (
        "S1",
        "MDCG 2019-16 Rev.1 Guidance on Cybersecurity for medical devices\n\n"
        "The medical device should have the highest possible security settings selected by "
        "default.",
    )
    scorer = fake_scorer({"security": {"guidance on cybersecurity": 3.0, "highest possible": 2.0}})
    answer = compose_semantic(
        "How should a device's security options be set out of the box?",
        [passage],
        ["MDCG 2019-16 Rev.1 Guidance on Cybersecurity for medical devices"],
        scorer,
        min_answer_score=0.5,
    ).text
    assert answer.startswith("The medical device should have the highest possible")
    assert "Guidance on Cybersecurity" not in answer


def test_a_list_item_is_scored_and_quoted_with_its_list_intro() -> None:
    # Regression (dev d011): "reduction of battery operating time;" alone does not say that it
    # is a significant change; the line introducing the list does.
    passage = (
        "S1",
        "Significant change: change of the design that alter:\n"
        "• change of the energy source;\n"
        "• reduction of battery operating time;\n"
        "• change of an alarm system.",
    )
    seen: list[str] = []

    def scorer(question: str, sentences: Sequence[str]) -> list[float]:
        seen.extend(sentences)
        return [3.0 if "battery" in sentence else -5.0 for sentence in sentences]

    answer = compose_semantic(
        "Is a reduction of battery operating time a significant change?",
        [passage],
        [],
        scorer,
        min_answer_score=0.5,
    ).text
    assert answer.startswith("Significant change: change of the design that alter: [S1]")
    assert "reduction of battery operating time" in answer
    assert "alarm system" not in answer  # a yes/no question is answered by its own item
    assert any(text.startswith("Significant change:") and "battery" in text for text in seen)


def test_an_exception_in_the_next_sentence_is_quoted_with_the_answer() -> None:
    # Regression (dev d031): "For externally provided components, ... apply instead." was left
    # out, so the answer read as "all components".
    passage = (
        "S1",
        "Requirements in this practice apply to all hardware and software components in the "
        "product with the exception of externally provided components. For externally provided "
        "components, requirements of Practice 1 (Security Management) apply instead. "
        "Practice 5 covers verification.",
    )
    scorer = fake_scorer({"practice 4": {"requirements in this practice": 3.0}})
    answer = compose_semantic(
        "Do the requirements of Practice 4 apply to every component?",
        [passage],
        [],
        scorer,
        min_answer_score=0.5,
    ).text
    assert "requirements of Practice 1 (Security Management) apply instead" in answer
    assert "Practice 5" not in answer


def test_an_open_question_gets_the_whole_list() -> None:
    passage = (
        "S1",
        "The report shall include:\n\u2022 the device identifier;\n\u2022 the incident date;\n"
        "\u2022 the corrective action.\nReports are sent electronically.",
    )
    scorer = fake_scorer({"report": {"incident date": 3.0}})
    answer = compose_semantic(
        "What must the report include?", [passage], [], scorer, min_answer_score=0.5
    ).text
    for item in ("The report shall include", "identifier", "incident date", "corrective action"):
        assert item in answer
    assert "electronically" not in answer


def test_a_sentence_that_refers_back_is_quoted_with_the_sentence_before_it() -> None:
    # Regression (dev): "This app should be classified as class I" does not say which app.
    passage = (
        "S1",
        "Apps that support conception calculate the fertility status of a user. "
        "This app should be classified as class I per Rule 11.",
    )
    scorer = fake_scorer({"conception": {"should be classified": 3.0}})
    answer = compose_semantic(
        "Which risk class has an app for conception support?",
        [passage],
        [],
        scorer,
        min_answer_score=0.5,
    ).text
    assert answer.startswith("Apps that support conception calculate")
    assert "class I per Rule 11" in answer


def test_a_question_for_a_class_or_a_period_needs_a_statement_that_gives_one() -> None:
    passage = ("S1", "Serious incidents must be reported to the competent authority at once.")
    scorer = fake_scorer({"incident": {"reported": 4.0}})
    for question in (
        "Within how many days must a serious incident be reported?",
        "Which class does a serious incident reporting app fall into?",
    ):
        answer = compose_semantic(question, [passage], [], scorer, min_answer_score=0.5)
        assert answer.text.startswith(ABSTAIN_MARKER), question
        assert answer.unanswered or answer.text


def test_the_asked_value_may_stand_in_a_following_sentence() -> None:
    passage = (
        "S1",
        "Serious incidents must be reported to the authority. The report is due no later than "
        "15 days after the manufacturer becomes aware.",
    )
    scorer = fake_scorer({"incident": {"must be reported": 4.0}})
    answer = compose_semantic(
        "Within how many days must a serious incident be reported?",
        [passage],
        [],
        scorer,
        min_answer_score=0.5,
    ).text
    assert "15 days" in answer


def test_a_figure_for_another_subject_is_not_an_answer() -> None:
    # Regression (dev-v1): the price of a car permit answered a question about motorcycles.
    passage = ("S1", "A parking permit for a car costs 40 euros per month for each resident.")
    scorer = fake_scorer({"permit": {"parking permit": 4.0}})
    answer = compose_semantic(
        "How much does a motorcycle permit cost per month?",
        [passage],
        [],
        scorer,
        min_answer_score=0.5,
    ).text
    assert answer.startswith(ABSTAIN_MARKER)
    assert '"motorcycle"' in answer


def test_a_part_without_an_answer_is_named_when_the_other_part_is_answered() -> None:
    scorer = fake_scorer({"contract": {"contracted either": 2.5}})
    answer = compose_semantic(
        "Who can contract the integrator, and what is the fee of the notified body?",
        [INTEGRATOR],
        [],
        scorer,
        min_answer_score=0.5,
    )
    assert "contracted either by the manufacturer" in answer.text
    assert answer.unanswered == ("what is the fee of the notified body?",)


def test_the_document_number_is_not_part_of_the_scored_question() -> None:
    asked: list[str] = []

    def scorer(question: str, sentences: Sequence[str]) -> list[float]:
        asked.append(question)
        return [2.0] * len(sentences)

    compose_semantic(
        "Under MDCG 2019-16 Rev.1, who can contract the integrator?",
        [INTEGRATOR],
        ["MDCG 2019-16 Rev.1: Guidance on Cybersecurity"],
        scorer,
        min_answer_score=0.5,
    )
    assert set(asked) == {"Who can contract the integrator?"}


def test_abbreviations_the_passages_define_are_written_out_for_scoring() -> None:
    text = "Hospital Information Systems (HIS) support patient management. LIS are not covered."
    filler = " ".join(f"Sentence number {n} is about something else here." for n in range(20))
    assert abbreviations(text) == {"HIS": "Hospital Information Systems"}
    assert abbreviations("The Medical Device Software (MDSW) and a List Of Items (XYZ)") == {
        "MDSW": "Medical Device Software"
    }
    assert abbreviations("the Guidance on Quality of Data (GQD)") == {
        "GQD": "Guidance on Quality of Data"
    }
    seen: list[str] = []

    def scorer(question: str, sentences: Sequence[str]) -> list[float]:
        seen.extend(sentences)
        return [3.0] * len(sentences)

    answer = compose_semantic(
        "Is a hospital information system a medical device?",
        [("S1", text), ("S2", f"HIS are not in themselves qualified as medical devices. {filler}")],
        [],
        scorer,
        min_answer_score=0.5,
    ).text
    assert any(text.startswith("Hospital Information Systems (HIS) are not") for text in seen)
    assert "HIS are not in themselves qualified" in answer  # the quote stays as printed


def test_one_question_about_two_things_is_two_questions() -> None:
    assert question_parts("What is the loan period for books and for DVDs?") == [
        "What is the loan period for books?",
        "What is the loan period for DVDs?",
    ]
    between = "What is the difference between software in class I and in class IIa?"
    assert question_parts(between) == [between]


def test_sentences_of_overlapping_chunks_take_one_place() -> None:
    sentence = "The integrator is contracted either by the manufacturer or the operator."
    scorer = fake_scorer({"contract": {"contracted either": 2.5}})
    answer = compose_semantic(
        "Who can contract the integrator?",
        [("S1", sentence), ("S2", sentence)],
        [],
        scorer,
        min_answer_score=0.5,
    ).text
    assert answer.count("contracted either") == 1


def test_when_questions_need_a_date() -> None:
    # Regression (dev v033): a sentence about the last revision answered "when is the next one?".
    past = "This revision of the guidance was published in May 2022 after a long consultation."
    due = "The next revision of the guidance is planned for June 2027 after a consultation."
    scorer = fake_scorer({"revis": {"revision": 4.0}, "published": {"revision": 4.0}})

    def ask(question: str, text: str) -> str:
        return compose_semantic(question, [("S1", text)], [], scorer, min_answer_score=0.5).text

    assert ask("When will the guidance be revised?", past).startswith(ABSTAIN_MARKER)
    assert "June 2027" in ask("When will the guidance be revised?", due)
    assert "May 2022" in ask("When was the guidance published?", past)
    undated = "This revision of the guidance was published after a long consultation of experts."
    assert ask("When was the guidance published?", undated).startswith(ABSTAIN_MARKER)


def test_a_measure_needs_its_subject_but_not_the_verb_of_the_question() -> None:
    scorer = fake_scorer({"": {"households": 4.0, "voltage": 4.0}})
    supply = ("S1", "Corvane Water supplies drinking water to about 226,000 households today.")
    hardness = compose_semantic(
        "What is the water hardness in the area?", [supply], [], scorer, min_answer_score=0.5
    ).text
    assert hardness.startswith(ABSTAIN_MARKER)
    inverter = ("S1", "The DC input voltage range of the inverter is 150 to 850 V.")
    accepted = compose_semantic(
        "What DC input voltage range does the inverter accept?",
        [inverter],
        [],
        scorer,
        min_answer_score=0.5,
    ).text
    assert "150 to 850 V" in accepted


def test_regulated_acts_are_not_interchangeable() -> None:
    assert other_act("Who certifies the software?", "The software is validated by the maker.") == (
        "certify",
        "validate",
    )
    assert other_act("Who approves the plan?", "The plan needs approval and verification.") is None
    assert other_act("Who approves the plan?", "The plan is kept for ten years.") is None
    assert other_act("What is the plan?", "The plan is verified.") is None


def test_the_noun_at_the_end_of_a_question_is_its_subject() -> None:
    # Regression (versions-v1 r09): "motorcycle" was taken for the verb of the question.
    passage = ["A residents' permit costs GBP 110 per year."]
    asked = "How much does a residents' permit cost for a motorcycle?"
    assert [word[:8] for word in unnamed_subject(asked, [], passage)] == ["motorcyc"]
    assert unnamed_subject("How long does a permit last?", [], ["A permit is for a year."]) == []


def test_missing_words_are_named_as_they_were_asked() -> None:
    question = "How much is the late fee for e-books notified late?"
    assert words_as_asked(question, ["e", "notifi"]) == ["e-books", "notified"]


CHANGES = (
    "S1",
    "Non-significant change: Examples:\n• change of battery chemistry;\n• change of the grip;",
)


def _titled_scorer(alone: float, titled: float):  # type: ignore[no-untyped-def]
    """The battery item scores ``alone`` by itself and ``titled`` below its document's title."""

    def score(question: str, sentences: Sequence[str]) -> list[float]:
        return [
            -9.0 if "battery" not in text else titled if text.startswith("Guide") else alone
            for text in sentences
        ]

    return score


def test_a_list_item_is_also_scored_with_the_title_of_its_document() -> None:
    def ask(scorer, sources=CHANGES):  # type: ignore[no-untyped-def]
        return compose_semantic(
            "May we swap the battery?", [sources], ["Guide to changes"], scorer,
            min_answer_score=0.3,
        ).text  # fmt: skip

    assert "change of battery chemistry" in ask(_titled_scorer(-6.0, 1.5))
    assert ask(_titled_scorer(-6.0, -3.0)).startswith("INSUFFICIENT_EVIDENCE")
    # A full sentence on the topic of the document is not yet an answer.
    sentence = ("S1", "The battery is described in the second part of the guide for changes.")
    assert ask(_titled_scorer(-6.0, 1.5), sentence).startswith("INSUFFICIENT_EVIDENCE")
    assert "The battery is described" in ask(_titled_scorer(-6.0, 4.5), sentence)


def test_the_passage_decides_between_sentences_that_fit_alike() -> None:
    sources = [
        ("S1", "Rule 11 applies to widgets that are used for taking decisions every day."),
        ("S2", "Widgets that monitor vital signs are in the highest class under the rule."),
    ]

    def scorer(question: str, sentences: Sequence[str]) -> list[float]:
        passages = {
            f"T\n{body}": score for (_, body), score in zip(sources, (1.0, 7.0), strict=True)
        }
        return [passages.get(text, 4.0 if "Rule 11" in text else 3.0) for text in sentences]

    answer = compose_semantic(
        "What about widgets that monitor vital signs?", sources, ["T", "T"], scorer,
        min_answer_score=0.3, statements_per_part=1,
    )  # fmt: skip
    assert answer.text.startswith("Widgets that monitor vital signs")


def test_the_same_sentence_of_another_edition_is_not_quoted_again() -> None:
    old = "The manufacturer shall report every serious incident of a widget within 15 days."
    repeated = old.replace("widget", "device")
    changed = old.replace("15", "10")
    scorer = fake_scorer({"report": {"serious incident": 3.0}})

    def ask(second: str) -> str:
        return compose_semantic(
            "When must incidents be reported?", [("S1", old), ("S2", second)], ["Old", "New"],
            scorer, min_answer_score=0.3,
        ).text  # fmt: skip

    assert "[S2]" not in ask(repeated)
    assert "within 10 days [S2]" in ask(changed)


def test_an_item_keeps_its_heading_across_a_footnote_and_an_outer_list() -> None:
    sentences = [
        "Significant change:",
        "Examples:",
        "22 This section should be considered for every kind of software.",
        "• new operating system;",
        "• new user interface, such as:",
        "o keyboard input to touchscreen;",
    ]
    assert list_intro(sentences, 3) == (0, 1)
    assert list_intro(sentences, 5) == (0, 1, 4)
