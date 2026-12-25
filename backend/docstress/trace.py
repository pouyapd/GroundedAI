"""Stage-level diagnosis: where did the fact get lost?

Stages, in pipeline order, each checked against ground truth that DocStress produced itself:

``extraction``  every fragment of the fact's sentence is in the extracted text of the page it
                was laid out on (whitespace-insensitive);
``retrieval``   the passages the answer was produced from, taken from the right document,
                contain the statement of the fact: its sentence from the start through the
                value (90% of that text, the value itself complete), possibly split over two
                passages;
``answer``      the oracle verdict (see :mod:`docstress.oracle`);
``citation``    a cited page is the page that shows the value.

A stage the target does not expose is ``unobservable``, never guessed. The *failed stage* is the
first stage that failed; when an earlier stage was unobservable the attribution says so
(``upstream_unobservable``): the failure showed at that stage but may have started earlier.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any, Literal

from docstress.edits import Expectation
from docstress.oracle import AnswerCheck, check_answer, normalise
from docstress.targets.base import Observation
from docstress.values import find_value, states

Stage = Literal["extraction", "retrieval", "answer", "citation"]
STAGES: tuple[Stage, ...] = ("extraction", "retrieval", "answer", "citation")
Status = Literal["pass", "fail", "unobservable", "not_reached"]
Attribution = Literal["exact", "upstream_unobservable"]

# The fact counts as retrieved when the passages from its document contain the value and at
# least this share of the characters of its sentence up to the value, in runs of MIN_MATCH
# characters or more (a sentence split by a page or chunk break may arrive in two passages).
RETRIEVAL_COVERAGE = 0.9
MIN_MATCH = 12


@dataclass(frozen=True, slots=True)
class StageResult:
    stage: Stage
    status: Status
    reason: str = ""


@dataclass(frozen=True, slots=True)
class Diagnosis:
    stages: tuple[StageResult, ...]
    answer: AnswerCheck
    passed: bool
    failed_stage: Stage | None
    attribution: Attribution | None
    latent: tuple[Stage, ...]  # stages that failed although the final outcome was correct
    warned: bool | None = None  # the target warned that its sources disagree (not scored)

    def status(self, stage: Stage) -> Status:
        return next(result.status for result in self.stages if result.stage == stage)

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "failed_stage": self.failed_stage,
            "attribution": self.attribution,
            "latent": list(self.latent),
            "verdict": self.answer.verdict,
            "warned": self.warned,
            "stages": [
                {"stage": r.stage, "status": r.status, "reason": r.reason} for r in self.stages
            ],
        }


def content_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{4,}", text.lower())}


def _extraction(expectation: Expectation, extracted: dict[str, list[str]] | None) -> StageResult:
    if extracted is None:
        return StageResult("extraction", "unobservable", "the target does not expose its text")
    location = expectation.location
    pages = extracted.get(location.filename)
    if pages is None:
        return StageResult("extraction", "fail", f"{location.filename} was not extracted at all")
    for page, fragment in location.fragments:
        if page > len(pages):
            return StageResult(
                "extraction", "fail", f"page {page} is missing (extracted {len(pages)} pages)"
            )
        if normalise(fragment) not in normalise(pages[page - 1]):
            return StageResult(
                "extraction", "fail", f"page {page} lost the text {normalise(fragment)!r}"
            )
    return StageResult("extraction", "pass")


def _pieces(sentence: str, fragments: tuple[str, ...]) -> list[tuple[int, str]]:
    """The parts of ``sentence`` laid out on different pages, with their offsets in it."""
    pieces, position = [], 0
    for fragment in fragments:
        found = sentence.find(fragment, position)
        if not fragment or found < 0:
            return [(0, sentence)]
        pieces.append((found, fragment))
        position = found + len(fragment)
    return pieces or [(0, sentence)]


def sentence_coverage(
    sentence: str, passages: list[str], fragments: tuple[str, ...] = ()
) -> list[bool]:
    """Which characters of ``sentence`` appear in the passages, as runs of at least
    ``MIN_MATCH`` characters (whitespace-insensitive). Scattered shared words do not count.

    A sentence split by a page break is matched page part by page part (``fragments``):
    between the parts, an extracted text has the page footer and the next page's header, so a
    short part such as "40 °C." never forms a long run with the words before it. A part shorter
    than ``MIN_MATCH`` counts only when it appears whole."""
    covered = [False] * len(sentence)
    for offset, piece in _pieces(sentence, fragments):
        minimum = min(MIN_MATCH, len(piece))
        for text in passages:
            matcher = SequenceMatcher(None, piece, normalise(text), autojunk=False)
            for block in matcher.get_matching_blocks():
                if block.size and block.size >= minimum:
                    start = offset + block.a
                    covered[start : start + block.size] = [True] * block.size
    return covered


def _retrieval(expectation: Expectation, observation: Observation) -> StageResult:
    if observation.passages is None:
        return StageResult("retrieval", "unobservable", "the target does not expose passages")
    location = expectation.location
    if not observation.passages:
        return StageResult("retrieval", "fail", "no passage was retrieved")
    own = [p.text for p in observation.passages if p.filename == location.filename]
    sentence = normalise(location.sentence)
    value_spans = find_value(sentence, expectation.expected)
    # The statement of the fact: the sentence from its start through the value. What follows
    # the value ("... so that the cooling air can circulate") is not needed to answer.
    # It is aligned as a whole sentence, so the value is matched together with its context.
    end = value_spans[0][1] if value_spans else len(sentence)
    fragments = tuple(normalise(text) for _, text in location.fragments)
    covered = sentence_coverage(sentence, own, fragments if len(fragments) > 1 else ())
    share = sum(covered[:end]) / end if end else 1.0
    value_covered = any(all(covered[a:b]) for a, b in value_spans)
    if value_covered and share >= RETRIEVAL_COVERAGE:
        return StageResult("retrieval", "pass")
    if any(states(normalise(text), expectation.expected) for text in own):
        return StageResult(
            "retrieval",
            "fail",
            f"the value was retrieved without the words that state it "
            f"({share:.0%} of the statement)",
        )
    return StageResult(
        "retrieval",
        "fail",
        f"no retrieved passage from {location.filename} states {expectation.expected.text}",
    )


def _citation(
    expectation: Expectation, observation: Observation, answer: AnswerCheck
) -> StageResult:
    if not answer.passed:
        return StageResult("citation", "not_reached", "the answer was not correct")
    if observation.citations is None:
        return StageResult("citation", "unobservable", "the target does not expose citations")
    location = expectation.location
    if not observation.citations:
        return StageResult("citation", "fail", "the answer cites no page")
    if any(
        c.filename == location.filename and c.page == location.value_page
        for c in observation.citations
    ):
        return StageResult("citation", "pass")
    cited = ", ".join(f"{c.filename} p. {c.page}" for c in observation.citations)
    return StageResult(
        "citation",
        "fail",
        f"cites {cited}; the value is on {location.filename} p. {location.value_page}",
    )


def diagnose(
    expectation: Expectation,
    observation: Observation,
    extracted: dict[str, list[str]] | None,
) -> Diagnosis:
    answer = check_answer(observation.answer, observation.abstained, expectation)
    reason = {
        "correct": "",
        "stale": f"states the outdated value {', '.join(answer.forbidden_found)}",
        "ambiguous": f"states both {expectation.expected.text} and "
        f"{', '.join(answer.forbidden_found)}",
        "missing": f"does not state {expectation.expected.text}",
        "abstained": "the target declined to answer",
    }[answer.verdict]
    if answer.verdict == "abstained" and observation.detail.get("refusal"):
        reason += f" (its reason: {observation.detail['refusal']})"
    if answer.verdict == "ambiguous" and observation.warned:
        reason += "; the target warned that its sources disagree"
    stages = (
        _extraction(expectation, extracted),
        _retrieval(expectation, observation),
        StageResult("answer", "pass" if answer.passed else "fail", reason),
        _citation(expectation, observation, answer),
    )
    passed = answer.passed and stages[3].status in ("pass", "unobservable")
    failed_stage: Stage | None = None
    attribution: Attribution | None = None
    latent: tuple[Stage, ...] = ()
    if passed:
        latent = tuple(r.stage for r in stages if r.status == "fail")
    else:
        for index, result in enumerate(stages):
            if result.status == "fail":
                failed_stage = result.stage
                hidden = any(r.status == "unobservable" for r in stages[:index])
                attribution = "upstream_unobservable" if hidden else "exact"
                break
    return Diagnosis(stages, answer, passed, failed_stage, attribution, latent, observation.warned)
