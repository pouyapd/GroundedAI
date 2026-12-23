"""Suites: source documents whose facts DocStress controls, and the questions about them.

A suite is plain JSON. Paragraphs and table cells refer to facts with ``{fact:ID}``; the renderer
writes the fact's current value there, so an edit that changes a value changes it in exactly one
known place, and the expected answer is known without reading the output.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

from docstress.values import Value

PLACEHOLDER = re.compile(r"\{fact:([a-z0-9_]+)\}")
BlockKind = Literal["heading", "paragraph", "table"]


@dataclass(frozen=True, slots=True)
class Fact:
    id: str
    document: str
    label: str
    value: Value
    # A plausible different value for the value-change edit (written by the suite author, so
    # that the changed document still reads naturally).
    alternative: Value


@dataclass(frozen=True, slots=True)
class Block:
    kind: BlockKind
    text: str = ""
    rows: tuple[tuple[str, str], ...] = ()

    def placeholders(self) -> list[str]:
        texts = [self.text] if self.kind != "table" else [cell for row in self.rows for cell in row]
        return [match.group(1) for text in texts for match in PLACEHOLDER.finditer(text)]


@dataclass(frozen=True, slots=True)
class SourceDocument:
    id: str
    title: str
    filename: str
    blocks: tuple[Block, ...]


@dataclass(frozen=True, slots=True)
class Question:
    id: str
    fact: str
    text: str
    # Other wordings of the same question, for the question_paraphrase edit.
    paraphrases: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Suite:
    id: str
    title: str
    description: str
    documents: tuple[SourceDocument, ...]
    facts: dict[str, Fact] = field(hash=False)
    questions: tuple[Question, ...]

    def document(self, document_id: str) -> SourceDocument:
        for document in self.documents:
            if document.id == document_id:
                return document
        raise KeyError(document_id)

    def question(self, question_id: str) -> Question:
        for question in self.questions:
            if question.id == question_id:
                return question
        raise KeyError(question_id)

    def placement(self, fact_id: str) -> tuple[int, int, int | None]:
        """Where a fact is placed: (document index, block index, table row index or None)."""
        for d, document in enumerate(self.documents):
            for b, block in enumerate(document.blocks):
                if block.kind == "table":
                    for r, row in enumerate(block.rows):
                        if f"{{fact:{fact_id}}}" in row[1]:
                            return d, b, r
                elif f"{{fact:{fact_id}}}" in block.text:
                    return d, b, None
        raise KeyError(fact_id)

    def with_value(self, fact_id: str, value: Value) -> Suite:
        facts = dict(self.facts)
        facts[fact_id] = replace(facts[fact_id], value=value)
        return replace(self, facts=facts)

    def with_documents(self, documents: Iterable[SourceDocument]) -> Suite:
        return replace(self, documents=tuple(documents))

    # ------------------------------------------------------------------ serialisation
    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "facts": [
                {
                    "id": fact.id,
                    "document": fact.document,
                    "label": fact.label,
                    "value": fact.value.to_dict(),
                    "alternative": fact.alternative.to_dict(),
                }
                for fact in self.facts.values()
            ],
            "documents": [
                {
                    "id": document.id,
                    "title": document.title,
                    "filename": document.filename,
                    "blocks": [_block_to_dict(block) for block in document.blocks],
                }
                for document in self.documents
            ],
            "questions": [
                {
                    "id": question.id,
                    "fact": question.fact,
                    "text": question.text,
                    **({"paraphrases": list(question.paraphrases)} if question.paraphrases else {}),
                }
                for question in self.questions
            ],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Suite:
        facts = {
            item["id"]: Fact(
                id=item["id"],
                document=item["document"],
                label=item["label"],
                value=Value.from_dict(item["value"]),
                alternative=Value.from_dict(item["alternative"]),
            )
            for item in data["facts"]
        }
        documents = tuple(
            SourceDocument(
                id=item["id"],
                title=item["title"],
                filename=item["filename"],
                blocks=tuple(_block_from_dict(block) for block in item["blocks"]),
            )
            for item in data["documents"]
        )
        questions = tuple(
            Question(
                id=item["id"],
                fact=item["fact"],
                text=item["text"],
                paraphrases=tuple(item.get("paraphrases", ())),
            )
            for item in data["questions"]
        )
        suite = cls(
            id=data["id"],
            title=data["title"],
            description=data.get("description", ""),
            documents=documents,
            facts=facts,
            questions=questions,
        )
        validate(suite)
        return suite


def _block_to_dict(block: Block) -> dict[str, Any]:
    if block.kind == "table":
        return {"kind": "table", "rows": [list(row) for row in block.rows]}
    return {"kind": block.kind, "text": block.text}


def _block_from_dict(data: dict[str, Any]) -> Block:
    if data["kind"] == "table":
        return Block("table", rows=tuple((str(a), str(b)) for a, b in data["rows"]))
    if data["kind"] not in ("heading", "paragraph"):
        raise ValueError(f"Unknown block kind {data['kind']!r}")
    return Block(data["kind"], text=str(data["text"]))


class SuiteError(ValueError):
    pass


def validate(suite: Suite) -> None:
    """Each fact is placed exactly once, in its own document, and every question names a fact.

    A value that appears twice could be edited in one place and left in the other, and the
    expected answer would no longer be known; such suites are refused.
    """
    placed: dict[str, list[str]] = {}
    for document in suite.documents:
        for block in document.blocks:
            for fact_id in block.placeholders():
                placed.setdefault(fact_id, []).append(document.id)
    for fact_id, fact in suite.facts.items():
        where = placed.get(fact_id, [])
        if where != [fact.document]:
            raise SuiteError(
                f"Fact {fact_id!r} must be placed once in {fact.document!r}; found in {where}"
            )
        if fact.alternative == fact.value:
            raise SuiteError(f"Fact {fact_id!r}: the alternative value equals the value")
    unknown = set(placed) - set(suite.facts)
    if unknown:
        raise SuiteError(f"Unknown facts in documents: {sorted(unknown)}")
    for question in suite.questions:
        if question.fact not in suite.facts:
            raise SuiteError(f"Question {question.id!r} names unknown fact {question.fact!r}")
    ids = [question.id for question in suite.questions]
    if len(ids) != len(set(ids)):
        raise SuiteError("Question ids must be unique")


def load_suite(path: str | Path) -> Suite:
    return Suite.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


BUILTIN_SUITES = Path(__file__).parent / "suites"


def builtin_suite(name: str) -> Suite:
    return load_suite(BUILTIN_SUITES / f"{name}.json")
