"""Run a suite against targets: every variant, every affected question, every target.

Each variant is rendered once and given to a fresh instance of every target, so no index or
cache carries over from one variant to the next. A test on an edited variant is *paired* with
the same question on the original documents: a *flip* is a question the target answered
correctly before the edit and fails after it. Flips are the robustness measure; failures on the
original documents are reported apart, as baseline failures.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field
from typing import Any

from docstress import __version__
from docstress.edits import ORIGINAL, Expectation, Prepared, Variant, generate_variants, prepare
from docstress.model import Question, Suite
from docstress.targets import Target, target_factory
from docstress.targets.base import Observation
from docstress.trace import Diagnosis, diagnose


@dataclass(frozen=True, slots=True)
class TargetSpec:
    name: str
    options: dict[str, Any] = field(default_factory=dict, hash=False)

    def build(self) -> Target:
        return target_factory(self.name, **self.options)()

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "options": dict(self.options)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TargetSpec:
        return cls(data["name"], dict(data.get("options", {})))


@dataclass(slots=True)
class Outcome:
    target: str
    variant: Variant
    question: Question
    expectation: Expectation
    observation: Observation
    diagnosis: Diagnosis
    baseline_passed: bool | None = None  # the same question on the original documents

    @property
    def flipped(self) -> bool:
        return (
            self.variant.family != "original"
            and bool(self.baseline_passed)
            and not (self.diagnosis.passed)
        )

    @property
    def key(self) -> str:
        return f"{self.target}::{self.variant.id}::{self.question.id}"


@dataclass(slots=True)
class RunResult:
    suite: Suite
    targets: dict[str, dict[str, Any]]  # name -> {"spec": ..., "describe": ...}
    variants: list[Variant]
    results: list[Outcome]
    documents: dict[str, dict[str, str]]  # variant id -> filename -> sha256
    pages: dict[str, dict[str, list[str]]] = field(default_factory=dict)  # variant -> file -> text
    version: str = __version__


def run_prepared(prepared: Prepared, build: Callable[[], Target], name: str) -> list[Outcome]:
    results: list[Outcome] = []
    with build() as target:
        if getattr(target, "needs_truth", False):
            target.bind_truth(prepared)  # type: ignore[attr-defined]
        target.open(prepared.rendered.documents)
        extracted = target.extracted_pages()
        for question in prepared.questions:
            expectation = prepared.expectations[question.id]
            observation = target.ask(question.text)
            results.append(
                Outcome(
                    name,
                    prepared.variant,
                    question,
                    expectation,
                    observation,
                    diagnose(expectation, observation, extracted),
                )
            )
    return results


def run_suite(
    suite: Suite,
    targets: Sequence[TargetSpec],
    variants: Sequence[Variant] | None = None,
    progress: Callable[[str], None] | None = None,
    facts: Collection[str] | None = None,
    on_variant: Callable[[Variant, list[Outcome]], None] | None = None,
) -> RunResult:
    """Run every target on the original documents and on each variant.

    ``facts`` limits the run to those facts: their variants, and only their questions on the
    original documents (the baseline for flips). ``on_variant`` receives each variant's outcomes
    as soon as every target has answered (for live progress; raising from it stops the run).
    """
    chosen = [ORIGINAL, *(variants if variants is not None else generate_variants(suite))]
    if facts:
        chosen = [v for v in chosen if v.fact is None or v.fact in facts]
    results: list[Outcome] = []
    described: dict[str, dict[str, Any]] = {}
    documents: dict[str, dict[str, str]] = {}
    pages: dict[str, dict[str, list[str]]] = {}
    for index, variant in enumerate(chosen, start=1):
        prepared = prepare(suite, variant)
        if facts:
            prepared = prepared.for_facts(facts)
        documents[variant.id] = {d.filename: d.sha256 for d in prepared.rendered.documents}
        pages[variant.id] = {d.filename: list(d.pages) for d in prepared.rendered.documents}
        outcomes: list[Outcome] = []
        for spec in targets:
            if spec.name not in described:
                with spec.build() as probe:
                    described[spec.name] = {"spec": spec.to_dict(), "describe": probe.describe()}
            outcomes.extend(run_prepared(prepared, spec.build, spec.name))
        results.extend(outcomes)
        if on_variant:
            on_variant(variant, outcomes)
        if progress:
            progress(f"[{index}/{len(chosen)}] {variant.id}")
    baseline = {
        (r.target, r.question.id): r.diagnosis.passed
        for r in results
        if r.variant.family == "original"
    }
    for result in results:
        result.baseline_passed = baseline.get((result.target, result.question.id))
    return RunResult(suite, described, chosen, results, documents, pages=pages)
