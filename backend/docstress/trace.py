"""Stage-level diagnosis: where did the fact get lost?

Stages, in pipeline order, each checked against ground truth that DocStress produced itself:

``extraction``  every fragment of the fact's sentence is in the extracted text of the page it
                was laid out on (whitespace-insensitive);
``retrieval``   a passage the answer was produced from comes from the right document, states the
                expected value and contains most of the fact sentence's words;
``answer``      the oracle verdict (see :mod:`docstress.oracle`);
``citation``    a cited page is the page that shows the value.

A stage the target does not expose is ``unobservable``, never guessed. The *failed stage* is the
first stage that failed; when an earlier stage was unobservable the attribution says so
(``upstream_unobservable``): the failure showed at that stage but may have started earlier.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

from docstress.edits import Expectation
from docstress.oracle import AnswerCheck, check_answer, normalise
from docstress.targets.base import Observation
from docstress.values import states

Stage = Literal["extraction", "retrieval", "answer", "citation"]
STAGES: tuple[Stage, ...] = ("extraction", "retrieval", "answer", "citation")
Status = Literal["pass", "fail", "unobservable", "not_reached"]
Attribution = Literal["exact", "upstream_unobservable"]

# Share of the fact sentence's content words a passage must contain to count as the evidence.
RETRIEVAL_WORD_SHARE = 0.6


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


def _retrieval(expectation: Expectation, observation: Observation) -> StageResult:
    if observation.passages is None:
        return StageResult("retrieval", "unobservable", "the target does not expose passages")
    location = expectation.location
    if not observation.passages:
        return StageResult("retrieval", "fail", "no passage was retrieved")
    words = content_words(location.sentence)
    best = 0.0
    for passage in observation.passages:
        if passage.filename != location.filename:
            continue
        text = normalise(passage.text)
        if not states(text, expectation.expected):
            continue
        share = len(words & content_words(text)) / len(words) if words else 1.0
        best = max(best, share)
        if share >= RETRIEVAL_WORD_SHARE:
            return StageResult("retrieval", "pass")
    if best:
        return StageResult(
            "retrieval",
            "fail",
            f"the value was retrieved without its sentence ({best:.0%} of its words)",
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
