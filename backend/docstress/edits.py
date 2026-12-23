"""Controlled edits and the expected answers they imply.

Every edit is applied by DocStress itself, so what a correct system must answer afterwards is
known by construction:

* ``value_change``: the fact's value is replaced by the suite's alternative value
  (40 °C -> 45 °C). Expected: the new value; the old value must not be given.
* ``boundary_shift``: the text is unchanged, only its layout moves: a page break inside the
  fact's sentence (just before or just after the value), or neutral filler text before the fact's
  paragraph, which moves it across fixed-size chunk boundaries. Expected: the same value as
  before, cited on the page that now shows it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from docstress.model import Question, Suite
from docstress.render import BreakMode, FactLocation, Layout, RenderedSuite, render_suite
from docstress.values import Value

Family = Literal["original", "value_change", "boundary_shift"]
FAMILIES: tuple[Family, ...] = ("value_change", "boundary_shift")
FILLER_STEPS = (150, 300, 450, 600)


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


def prepare(suite: Suite, variant: Variant) -> Prepared:
    """Apply the variant's edits, render the documents and derive the expected answers."""
    edited = suite
    page_breaks: dict[str, BreakMode] = {}
    filler: dict[str, int] = {}
    forbidden: dict[str, tuple[Value, ...]] = {}
    for edit in variant.edits:
        fact = edited.facts[edit.fact]
        if edit.family == "value_change":
            new = Value.from_dict(edit.params["to"])
            if new == fact.value:
                raise ValueError(f"value_change on {edit.fact} does not change the value")
            forbidden[edit.fact] = (fact.value,)
            edited = edited.with_value(edit.fact, new)
        elif edit.family == "boundary_shift":
            mode = edit.params["mode"]
            if mode == "page_split":
                page_breaks[edit.fact] = edit.params["where"]
            elif mode == "filler":
                filler[edit.fact] = int(edit.params["chars"])
            else:
                raise ValueError(f"Unknown boundary_shift mode {mode!r}")
        else:
            raise ValueError(f"Unknown edit family {edit.family!r}")
    rendered = render_suite(edited, Layout(page_breaks=page_breaks, filler=filler))
    touched = {edit.fact for edit in variant.edits}
    questions = tuple(q for q in edited.questions if not touched or q.fact in touched)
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


def generate_variants(
    suite: Suite,
    families: tuple[Family, ...] = FAMILIES,
    filler_steps: tuple[int, ...] = FILLER_STEPS,
) -> list[Variant]:
    """One variant per fact and edit setting. Facts no question asks about are skipped."""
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
    return variants
