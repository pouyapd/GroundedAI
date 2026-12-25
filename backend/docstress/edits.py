"""Controlled edits and the expected answers they imply.

Every edit is applied by DocStress itself, so what a correct system must answer afterwards is
known by construction. Six families:

* ``value_change``: the fact's value is replaced by the suite's alternative value
  (40 °C -> 45 °C). Expected: the new value; the old value must not be given.
* ``boundary_shift``: the text is unchanged, only its layout moves: a page break inside the
  fact's sentence (just before or just after the value), or neutral filler text before the fact's
  paragraph, which moves it across fixed-size chunk boundaries. Expected: the same value, cited
  on the page that now shows it.
* ``unit_restate``: the same value written another way (40 °C -> 40 degrees Celsius).
  Expected: the same value.
* ``structure_change``: a fact stated in a sentence moves into a table row (label | value), or
  a table row becomes a sentence ("The net weight is 86 kg."). Expected: the same value.
* ``superseded_edition``: the value changes and the previous edition of the document stays in
  the collection, marked as superseded on its first page. Expected: the new value; the old one
  must not be given.
* ``question_paraphrase``: the documents are unchanged and the question is asked in other
  words. Expected: the same value.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass, field, replace
from typing import Any, Literal

from docstress.model import PLACEHOLDER, Block, Question, SourceDocument, Suite
from docstress.render import BreakMode, FactLocation, Layout, RenderedSuite, render_suite
from docstress.values import Value, restated

Family = Literal[
    "original",
    "value_change",
    "boundary_shift",
    "unit_restate",
    "structure_change",
    "superseded_edition",
    "question_paraphrase",
]
FAMILIES: tuple[Family, ...] = (
    "value_change",
    "boundary_shift",
    "unit_restate",
    "structure_change",
    "superseded_edition",
    "question_paraphrase",
)
FILLER_STEPS = (150, 300, 450, 600)
SUPERSEDED_NOTICE = (
    "This edition has been superseded by a later edition and is kept for reference only. "
    "Do not use it for installation, operation or service."
)
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+(?=[A-Z(])")


class EditError(ValueError):
    """The edit cannot be applied to this fact (the variant is not generated)."""


@dataclass(frozen=True, slots=True)
class Edit:
    family: Family
    fact: str
    params: dict[str, Any] = field(default_factory=dict, hash=False)

    def to_dict(self) -> dict[str, Any]:
        return {"family": self.family, "fact": self.fact, "params": dict(self.params)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Edit:
        return cls(data["family"], data["fact"], dict(data.get("params", {})))


@dataclass(frozen=True, slots=True)
class Variant:
    id: str
    edits: tuple[Edit, ...]
    description: str

    @property
    def family(self) -> Family:
        return self.edits[0].family if self.edits else "original"

    @property
    def fact(self) -> str | None:
        return self.edits[0].fact if self.edits else None

    @property
    def setting(self) -> str:
        """The edit's setting without the fact: 'filler_300', 'to_table', 'paraphrase_1'..."""
        if not self.edits:
            return "original"
        edit = self.edits[0]
        params = edit.params
        if edit.family == "boundary_shift":
            if params["mode"] == "page_split":
                return f"page_split_{params['where']}"
            return f"filler_{params['chars']}"
        if edit.family == "structure_change":
            return str(params["direction"])
        if edit.family == "question_paraphrase":
            return f"paraphrase_{int(params['index']) + 1}"
        return edit.family

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "description": self.description,
            "edits": [edit.to_dict() for edit in self.edits],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Variant:
        return cls(data["id"], tuple(Edit.from_dict(e) for e in data["edits"]), data["description"])


ORIGINAL = Variant("original", (), "The documents as written")


@dataclass(frozen=True, slots=True)
class Expectation:
    question: str
    fact: str
    expected: Value
    forbidden: tuple[Value, ...]
    location: FactLocation


@dataclass(frozen=True, slots=True)
class Prepared:
    variant: Variant
    suite: Suite
    rendered: RenderedSuite
    questions: tuple[Question, ...]
    expectations: dict[str, Expectation]

    def only(self, question_id: str) -> Prepared:
        """The same documents, asked one question."""
        return replace(
            self,
            questions=tuple(q for q in self.questions if q.id == question_id),
            expectations={question_id: self.expectations[question_id]},
        )

    def for_facts(self, facts: Collection[str]) -> Prepared:
        """The same documents, asked only the questions about these facts."""
        kept = tuple(q for q in self.questions if q.fact in facts)
        expectations = {q.id: self.expectations[q.id] for q in kept}
        return replace(self, questions=kept, expectations=expectations)


# ----------------------------------------------------------------- source-level rewrites
def _replace_block(suite: Suite, document_index: int, blocks: list[Block]) -> Suite:
    documents = list(suite.documents)
    documents[document_index] = replace(documents[document_index], blocks=tuple(blocks))
    return suite.with_documents(documents)


def to_table(suite: Suite, fact_id: str) -> Suite:
    """Move the sentence stating the fact out of its paragraph into a one-row table after it."""
    d, b, row = suite.placement(fact_id)
    if row is not None:
        raise EditError(f"{fact_id} is already in a table")
    block = suite.documents[d].blocks[b]
    if block.kind != "paragraph":
        raise EditError(f"{fact_id} is in a {block.kind}")
    sentences = _SENTENCE_BREAK.split(block.text)
    token = f"{{fact:{fact_id}}}"
    (hit,) = [i for i, sentence in enumerate(sentences) if token in sentence]
    if len(PLACEHOLDER.findall(sentences[hit])) > 1:
        raise EditError(f"the sentence of {fact_id} states other facts too")
    rest = " ".join(s for i, s in enumerate(sentences) if i != hit)
    blocks = list(suite.documents[d].blocks)
    table = Block("table", rows=((suite.facts[fact_id].label, token),))
    blocks[b : b + 1] = [Block("paragraph", text=rest), table] if rest else [table]
    return _replace_block(suite, d, blocks)


def to_prose(suite: Suite, fact_id: str) -> Suite:
    """Turn the fact's table row into a sentence placed after the table."""
    d, b, row = suite.placement(fact_id)
    if row is None:
        raise EditError(f"{fact_id} is not in a table")
    block = suite.documents[d].blocks[b]
    label, cell = block.rows[row]
    if cell.strip() != f"{{fact:{fact_id}}}":
        raise EditError(f"the cell of {fact_id} holds more than the value")
    rows = tuple(r for i, r in enumerate(block.rows) if i != row)
    sentence = Block("paragraph", text=f"The {label[:1].lower()}{label[1:]} is {cell.strip()}.")
    blocks = list(suite.documents[d].blocks)
    blocks[b : b + 1] = [Block("table", rows=rows), sentence] if rows else [sentence]
    return _replace_block(suite, d, blocks)


def superseded_copy(document: SourceDocument, suite: Suite) -> SourceDocument:
    """The document as it stands in ``suite``, with its values written in, marked superseded."""

    def literal(text: str) -> str:
        return PLACEHOLDER.sub(lambda m: suite.facts[m.group(1)].value.text, text)

    blocks = [
        Block(b.kind, text=literal(b.text), rows=tuple((lab, literal(v)) for lab, v in b.rows))
        for b in document.blocks
    ]
    stem = document.filename.removesuffix(".pdf")
    return SourceDocument(
        id=f"{document.id}_superseded",
        title=f"{document.title} (superseded edition)",
        filename=f"{stem}_superseded_edition.pdf",
        blocks=(Block("paragraph", text=suite.superseded_notice or SUPERSEDED_NOTICE), *blocks),
    )


# ----------------------------------------------------------------------------- prepare
def prepare(suite: Suite, variant: Variant) -> Prepared:
    """Apply the variant's edits, render the documents and derive the expected answers."""
    edited = suite
    page_breaks: dict[str, BreakMode] = {}
    filler: dict[str, int] = {}
    surface: dict[str, str] = {}
    forbidden: dict[str, tuple[Value, ...]] = {}
    wording: dict[str, str] = {}
    extra: list[SourceDocument] = []
    for edit in variant.edits:
        fact = edited.facts[edit.fact]
        family = edit.family
        if family in ("value_change", "superseded_edition"):
            new = Value.from_dict(edit.params["to"])
            if new == fact.value:
                raise EditError(f"{family} on {edit.fact} does not change the value")
            if family == "superseded_edition":
                d, _, _ = edited.placement(edit.fact)
                extra.append(superseded_copy(edited.documents[d], edited))
            forbidden[edit.fact] = (fact.value,)
            edited = edited.with_value(edit.fact, new)
        elif family == "boundary_shift":
            mode = edit.params["mode"]
            if mode == "page_split":
                page_breaks[edit.fact] = edit.params["where"]
            elif mode == "filler":
                filler[edit.fact] = int(edit.params["chars"])
            else:
                raise EditError(f"Unknown boundary_shift mode {mode!r}")
        elif family == "unit_restate":
            form = restated(fact.value)
            if form is None:
                raise EditError(f"{fact.value.text} has no other written form")
            surface[edit.fact] = form
        elif family == "structure_change":
            direction = edit.params["direction"]
            edited = (
                to_table(edited, edit.fact)
                if direction == "to_table"
                else to_prose(edited, edit.fact)
            )
        elif family == "question_paraphrase":
            question = edited.question(edit.params["question"])
            wording[question.id] = question.paraphrases[int(edit.params["index"])]
        else:
            raise EditError(f"Unknown edit family {family!r}")
    if extra:
        edited = edited.with_documents([*edited.documents, *extra])
    rendered = render_suite(edited, Layout(page_breaks=page_breaks, filler=filler, surface=surface))
    touched = {edit.fact for edit in variant.edits}
    questions = tuple(
        replace(q, text=wording[q.id]) if q.id in wording else q
        for q in edited.questions
        if (not touched or q.fact in touched) and (not wording or q.id in wording)
    )
    expectations = {
        q.id: Expectation(
            question=q.id,
            fact=q.fact,
            expected=edited.facts[q.fact].value,
            forbidden=forbidden.get(q.fact, ()),
            location=rendered.locations[q.fact],
        )
        for q in questions
    }
    return Prepared(variant, edited, rendered, questions, expectations)


# ------------------------------------------------------------------------- generation
def _applies(suite: Suite, variant: Variant) -> bool:
    try:
        prepare(suite, variant)
    except EditError:
        return False
    return True


def generate_variants(
    suite: Suite,
    families: tuple[Family, ...] = FAMILIES,
    filler_steps: tuple[int, ...] = FILLER_STEPS,
) -> list[Variant]:
    """One variant per fact and edit setting. Facts no question asks about are skipped, and so
    are edits that cannot change anything for a fact (a table row cannot be split by a page
    break, a value in months has no second written form)."""
    asked = sorted({q.fact for q in suite.questions})
    variants: list[Variant] = []
    for fact_id in asked:
        fact = suite.facts[fact_id]
        if "value_change" in families:
            variants.append(
                Variant(
                    f"value_change/{fact_id}",
                    (Edit("value_change", fact_id, {"to": fact.alternative.to_dict()}),),
                    f"{fact.label}: {fact.value.text} changed to {fact.alternative.text}",
                )
            )
        if "boundary_shift" in families:
            for where in ("before_value", "after_value"):
                split = Variant(
                    f"boundary_shift/{fact_id}/page_split_{where}",
                    (Edit("boundary_shift", fact_id, {"mode": "page_split", "where": where}),),
                    f"{fact.label}: page break inside the sentence, {where.replace('_', ' ')}",
                )
                # A table row is never split, and a value that ends its sentence has no text
                # after it: such a "split" would leave the layout unchanged, so it is skipped.
                if len(prepare(suite, split).rendered.locations[fact_id].pages) > 1:
                    variants.append(split)
            for chars in filler_steps:
                variants.append(
                    Variant(
                        f"boundary_shift/{fact_id}/filler_{chars}",
                        (Edit("boundary_shift", fact_id, {"mode": "filler", "chars": chars}),),
                        f"{fact.label}: {chars} characters of neutral text inserted before it",
                    )
                )
        if "unit_restate" in families and (form := restated(fact.value)) is not None:
            variants.append(
                Variant(
                    f"unit_restate/{fact_id}",
                    (Edit("unit_restate", fact_id),),
                    f"{fact.label}: written as {form} instead of {fact.value.text}",
                )
            )
        if "structure_change" in families:
            in_table = suite.placement(fact_id)[2] is not None
            direction = "to_prose" if in_table else "to_table"
            change = Variant(
                f"structure_change/{fact_id}/{direction}",
                (Edit("structure_change", fact_id, {"direction": direction}),),
                f"{fact.label}: moved from a table row into a sentence"
                if in_table
                else f"{fact.label}: moved from its sentence into a table row",
            )
            if _applies(suite, change):
                variants.append(change)
        if "superseded_edition" in families:
            variants.append(
                Variant(
                    f"superseded_edition/{fact_id}",
                    (Edit("superseded_edition", fact_id, {"to": fact.alternative.to_dict()}),),
                    f"{fact.label}: changed to {fact.alternative.text}; the previous edition "
                    f"with {fact.value.text} stays in the collection, marked superseded",
                )
            )
        if "question_paraphrase" in families:
            for question in suite.questions:
                if question.fact != fact_id:
                    continue
                for index, text in enumerate(question.paraphrases):
                    variants.append(
                        Variant(
                            f"question_paraphrase/{question.id}/{index + 1}",
                            (
                                Edit(
                                    "question_paraphrase",
                                    fact_id,
                                    {"question": question.id, "index": index},
                                ),
                            ),
                            f'{fact.label}: asked as "{text}"',
                        )
                    )
    return variants
