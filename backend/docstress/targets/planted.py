"""Planted-bug targets: a perfect system with one known defect each.

They check DocStress itself. For each planted target the tests that must fail, and the stage
each failure must be attributed to, are known without running it (``predict``). If DocStress
attributes a failure to another stage, misses a planted failure or reports one that was not
planted, the fault is in DocStress.

``planted-extraction``  loses table rows when it reads a PDF (lines with a wide gap between a
                        label and a value), and so cannot answer about them;
``planted-retrieval``   retrieves only the part of a sentence on its first page, so a fact whose
                        sentence is split by a page break is never retrieved with its value;
``planted-stale``       keeps answering with the value it read first (an answer cache that is
                        not invalidated when a document changes);
``planted-citation``    always cites page 1.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence

from docstress.edits import Expectation, Prepared
from docstress.render import RenderedDocument
from docstress.targets.base import Citation, Observation, Passage
from docstress.targets.reference import ReferenceTarget
from docstress.trace import Stage

TABLE_LINE = re.compile(r"\S {2,}\S")


def _drop_table_lines(text: str) -> str:
    return "\n".join(line for line in text.split("\n") if not TABLE_LINE.search(line))


class _Planted(ReferenceTarget):
    stage: Stage

    def _expectation(self, question: str) -> Expectation | None:
        return self._by_text.get(question)


class PlantedExtraction(_Planted):
    name = "planted-extraction"
    stage: Stage = "extraction"

    def open(self, documents: Sequence[RenderedDocument]) -> None:
        super().open(documents)
        self._pages = {d.filename: [_drop_table_lines(p) for p in d.pages] for d in documents}

    def extracted_pages(self) -> dict[str, list[str]]:
        return {name: list(pages) for name, pages in self._pages.items()}

    def ask(self, question: str) -> Observation:
        expectation = self._expectation(question)
        if expectation is not None and predict_extraction(expectation):
            return Observation(None, True, (), ())  # the text is gone, nothing to answer from
        return super().ask(question)


class PlantedRetrieval(_Planted):
    name = "planted-retrieval"
    stage: Stage = "retrieval"

    def ask(self, question: str) -> Observation:
        expectation = self._expectation(question)
        if expectation is not None and predict_retrieval(expectation):
            location = expectation.location
            first_page, first_part = location.fragments[0]
            passage = Passage(location.filename, (first_page,), first_part)
            return Observation(None, True, (passage,), ())
        return super().ask(question)


class PlantedStale(_Planted):
    name = "planted-stale"
    stage: Stage = "answer"

    def ask(self, question: str) -> Observation:
        observed = super().ask(question)
        expectation = self._expectation(question)
        if expectation is not None and predict_answer(expectation):
            return Observation(
                f"{expectation.forbidden[0].text}.",
                False,
                observed.passages,
                observed.citations,
            )
        return observed


class PlantedCitation(_Planted):
    name = "planted-citation"
    stage: Stage = "citation"

    def ask(self, question: str) -> Observation:
        observed = super().ask(question)
        expectation = self._expectation(question)
        if expectation is None:
            return observed
        return Observation(
            observed.answer,
            observed.abstained,
            observed.passages,
            (Citation(expectation.location.filename, 1),),
        )


# ---------------------------------------------------------------- predictions from truth
def predict_extraction(expectation: Expectation) -> bool:
    # A table row is rendered as one line: the label padded to a fixed width, then the value.
    return any(TABLE_LINE.search(fragment) for _, fragment in expectation.location.fragments)


def predict_retrieval(expectation: Expectation) -> bool:
    location = expectation.location
    return len(location.pages) > 1 and location.value_page != location.pages[0]


def predict_answer(expectation: Expectation) -> bool:
    return bool(expectation.forbidden)


def predict_citation(expectation: Expectation) -> bool:
    return expectation.location.value_page != 1


PREDICTIONS: dict[str, tuple[Stage, Callable[[Expectation], bool]]] = {
    "planted-extraction": ("extraction", predict_extraction),
    "planted-retrieval": ("retrieval", predict_retrieval),
    "planted-stale": ("answer", predict_answer),
    "planted-citation": ("citation", predict_citation),
}


def predicted_failures(target: str, prepared: Prepared) -> set[str]:
    """Question ids of ``prepared`` that the planted target must fail."""
    _, predicate = PREDICTIONS[target]
    return {q for q, expectation in prepared.expectations.items() if predicate(expectation)}
