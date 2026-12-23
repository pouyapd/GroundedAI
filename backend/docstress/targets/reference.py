"""Control targets that read the ground truth.

``ReferenceTarget`` answers every question perfectly from the truth DocStress rendered: it must
pass every test. If it ever fails, the fault is in DocStress (an edit, the renderer or a
check), not in a system under test. ``BlindReferenceTarget`` answers perfectly but exposes
nothing except the answer, which checks that hidden stages are reported as unobservable.
"""

from __future__ import annotations

from collections.abc import Sequence

from docstress.edits import Expectation, Prepared
from docstress.render import RenderedDocument
from docstress.targets.base import Citation, Observation, Passage, Target


class ReferenceTarget(Target):
    name = "reference"
    needs_truth = True

    def __init__(self) -> None:
        self._prepared: Prepared | None = None
        self._by_text: dict[str, Expectation] = {}

    def bind_truth(self, prepared: Prepared) -> None:
        self._prepared = prepared
        self._by_text = {
            q.text: prepared.expectations[q.id]
            for q in prepared.questions
            if q.id in prepared.expectations
        }

    def open(self, documents: Sequence[RenderedDocument]) -> None:
        self._documents = list(documents)

    def ask(self, question: str) -> Observation:
        expectation = self._by_text.get(question)
        if expectation is None:
            return Observation(None, True, (), ())
        location = expectation.location
        return Observation(
            answer=f"{expectation.expected.text}.",
            abstained=False,
            passages=(Passage(location.filename, location.pages, location.sentence),),
            citations=(Citation(location.filename, location.value_page),),
        )

    def extracted_pages(self) -> dict[str, list[str]]:
        return {d.filename: list(d.pages) for d in self._documents}


class BlindReferenceTarget(ReferenceTarget):
    name = "reference-blind"

    def ask(self, question: str) -> Observation:
        observed = super().ask(question)
        return Observation(observed.answer, observed.abstained)

    def extracted_pages(self) -> None:  # type: ignore[override]
        return None
