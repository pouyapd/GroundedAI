"""What DocStress needs from a system under test, and what it may optionally expose.

A target must answer questions about the documents it was given. Everything else is optional,
and DocStress never fills a gap by guessing: a stage the target does not expose is reported as
*unobservable*.

* ``extracted_pages()``: the text the target extracted from each document, page by page;
* ``Observation.passages``: the passages the answer was produced from, with their pages;
* ``Observation.citations``: the pages the target shows to the user as the source;
* ``Observation.warned``: whether the target warned that its sources disagree (reported next to
  the verdict, never used to change it).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Self

from docstress.render import RenderedDocument


@dataclass(frozen=True, slots=True)
class Passage:
    filename: str
    pages: tuple[int, ...]
    text: str


@dataclass(frozen=True, slots=True)
class Citation:
    filename: str
    page: int


@dataclass(frozen=True, slots=True)
class Observation:
    answer: str | None
    abstained: bool
    passages: tuple[Passage, ...] | None = None  # None: not exposed
    citations: tuple[Citation, ...] | None = None  # None: not exposed
    detail: dict[str, Any] = field(default_factory=dict)
    # Did the target warn the user that its sources disagree? None: it has no such warning.
    warned: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "answer": self.answer,
            "abstained": self.abstained,
            "passages": None
            if self.passages is None
            else [
                {"filename": p.filename, "pages": list(p.pages), "text": p.text}
                for p in self.passages
            ],
            "citations": None
            if self.citations is None
            else [{"filename": c.filename, "page": c.page} for c in self.citations],
            "detail": self.detail,
            "warned": self.warned,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Observation:
        passages = data.get("passages")
        citations = data.get("citations")
        return cls(
            answer=data.get("answer"),
            abstained=bool(data.get("abstained")),
            passages=None
            if passages is None
            else tuple(Passage(p["filename"], tuple(p["pages"]), p["text"]) for p in passages),
            citations=None
            if citations is None
            else tuple(Citation(c["filename"], int(c["page"])) for c in citations),
            detail=dict(data.get("detail", {})),
            warned=data.get("warned"),
        )


class Target(ABC):
    """A system under test. ``open`` indexes the documents; ``ask`` answers one question."""

    name: str = "target"

    def describe(self) -> dict[str, Any]:
        """Name and settings, recorded with every result so that a case can be replayed."""
        return {"name": self.name}

    @abstractmethod
    def open(self, documents: Sequence[RenderedDocument]) -> None: ...

    @abstractmethod
    def ask(self, question: str) -> Observation: ...

    def extracted_pages(self) -> dict[str, list[str]] | None:
        """Extracted text per document filename and page; None when the target hides it."""
        return None

    def close(self) -> None:  # noqa: B027 - optional hook
        pass

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
