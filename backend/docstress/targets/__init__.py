"""Systems under test, by name."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from docstress.targets.base import Citation, Observation, Passage, Target

TARGETS: dict[str, str] = {
    "grounded": "docstress.targets.grounded:GroundedTarget",
    "naive": "docstress.targets.naive:NaiveTarget",
    "reference": "docstress.targets.reference:ReferenceTarget",
    "reference-blind": "docstress.targets.reference:BlindReferenceTarget",
    "http": "docstress.targets.http:HttpTarget",
    "planted-extraction": "docstress.targets.planted:PlantedExtraction",
    "planted-retrieval": "docstress.targets.planted:PlantedRetrieval",
    "planted-stale": "docstress.targets.planted:PlantedStale",
    "planted-citation": "docstress.targets.planted:PlantedCitation",
}


def target_factory(name: str, **options: Any) -> Callable[[], Target]:
    """A callable that builds a fresh target; each variant is tested on a fresh index."""
    if name not in TARGETS:
        raise KeyError(f"Unknown target {name!r}; known: {', '.join(sorted(TARGETS))}")
    module_name, _, class_name = TARGETS[name].partition(":")

    def build() -> Target:
        import importlib

        cls = getattr(importlib.import_module(module_name), class_name)
        target: Target = cls(**options)
        return target

    return build


__all__ = ["TARGETS", "Citation", "Observation", "Passage", "Target", "target_factory"]
