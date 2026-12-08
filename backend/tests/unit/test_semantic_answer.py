"""Relevance v5: sentences chosen by meaning (the cross-encoder is replaced by a fake)."""

from __future__ import annotations

from collections.abc import Sequence

from groundedai.generation.extractive import ExtractiveDemoChatModel
from groundedai.generation.prompts import ABSTAIN_MARKER
from groundedai.generation.semantic_answer import compose_semantic, question_parts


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
    )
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
    )
    assert "contracted either by the manufacturer or the operator" in answer
    assert "installation and configuration" in answer
    assert "vary in size" not in answer


def test_no_sentence_scoring_high_enough_is_a_refusal() -> None:
    answer = compose_semantic(
        "What is the annual fee?", [INTEGRATOR], [], fake_scorer({}), min_answer_score=0.5
    )
    assert answer.startswith(ABSTAIN_MARKER)


def test_a_code_the_passages_do_not_name_is_refused_whatever_the_score() -> None:
    passage = ("S1", "Code C1007 refers to a software security vulnerability in Annex C.")
    scorer = fake_scorer({"code": {"code": 4.0}})
    answer = compose_semantic(
        "What does code C2009 refer to?", [passage], [], scorer, min_answer_score=0.5
    )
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
    )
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
