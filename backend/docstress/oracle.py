"""The answer verdict: does the answer state the expected value, and only that value?

Deterministic and model-free. Verdicts:

``correct``    the expected value is stated and no forbidden (outdated) value is;
``stale``      a forbidden value is stated and the expected one is not: the old fact survived;
``ambiguous``  both are stated, so a reader cannot tell which applies;
``missing``    the answer does not state the expected value (wrong figure, garbled, unrelated);
``abstained``  the target declined to answer.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from docstress.edits import Expectation
from docstress.values import states

Verdict = Literal["correct", "stale", "ambiguous", "missing", "abstained"]


@dataclass(frozen=True, slots=True)
class AnswerCheck:
    verdict: Verdict
    expected_found: bool
    forbidden_found: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return self.verdict == "correct"


def normalise(text: str) -> str:
    return " ".join(text.split())


def check_answer(answer: str | None, abstained: bool, expectation: Expectation) -> AnswerCheck:
    if abstained or not answer:
        return AnswerCheck("abstained", False, ())
    text = normalise(answer)
    expected = states(text, expectation.expected)
    forbidden = tuple(v.text for v in expectation.forbidden if states(text, v))
    if expected and not forbidden:
        return AnswerCheck("correct", True, ())
    if expected:
        return AnswerCheck("ambiguous", True, forbidden)
    if forbidden:
        return AnswerCheck("stale", False, forbidden)
    return AnswerCheck("missing", False, ())
