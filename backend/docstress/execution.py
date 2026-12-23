"""One run as the UIs start it: plan it, execute it with live progress, allow cancelling.

Shared by the local web app and the in-browser demo, so both choose variants, count progress and
report partial results the same way. No web framework is imported here.
"""

from __future__ import annotations

from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from typing import Any

from docstress.catalog import UI_TARGETS
from docstress.edits import FAMILIES, Family, Variant, generate_variants
from docstress.model import Suite, builtin_suite
from docstress.report import build_report
from docstress.runner import Outcome, TargetSpec, run_suite


class RunCancelled(Exception):
    """The user stopped the run."""


@dataclass(slots=True)
class Plan:
    suite: Suite
    specs: list[TargetSpec]
    variants: list[Variant]
    facts: frozenset[str]

    @property
    def total(self) -> int:
        """Progress steps: the original documents plus every variant."""
        return len(self.variants) + 1


def plan_run(
    suite_id: str,
    targets: Collection[str],
    families: Collection[str] | None = None,
    facts: Collection[str] | None = None,
    http_url: str | None = None,
) -> Plan:
    """Validate a run request from a UI. Raises ValueError with a message for the user."""
    names = list(dict.fromkeys(targets))
    if not names:
        raise ValueError("Choose at least one target")
    unknown = [t for t in names if t not in UI_TARGETS and t != "http"]
    if unknown:
        raise ValueError(f"Unknown targets: {', '.join(unknown)}")
    bad = [f for f in families or () if f not in FAMILIES]
    if bad:
        raise ValueError(f"Unknown edit families: {', '.join(bad)}")
    try:
        suite = builtin_suite(suite_id)
    except FileNotFoundError as error:
        raise ValueError(f"Unknown suite {suite_id!r}") from error
    chosen_facts = frozenset(facts or ())
    missing = sorted(chosen_facts - set(suite.facts))
    if missing:
        raise ValueError(f"Unknown facts: {', '.join(missing)}")
    specs: list[TargetSpec] = []
    for name in names:
        if name == "http":
            if not http_url:
                raise ValueError("The HTTP target needs the URL of your system")
            specs.append(TargetSpec("http", {"url": http_url}))
        else:
            specs.append(TargetSpec(name))
    selected: tuple[Family, ...] = tuple(f for f in FAMILIES if not families or f in families)
    variants = generate_variants(suite, families=selected)
    if chosen_facts:
        variants = [v for v in variants if v.fact in chosen_facts]
    return Plan(suite, specs, variants, chosen_facts)


@dataclass(slots=True)
class Progress:
    """What the UIs show while a run executes: counts only, all measured."""

    total: int
    done: int = 0
    last: str | None = None
    # target -> {"tests": answered so far, "failed": failing so far}
    tally: dict[str, dict[str, int]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"done": self.done, "total": self.total, "last": self.last, "tally": self.tally}


def execute(
    plan: Plan,
    on_progress: Callable[[Progress], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """Run the plan and return the report. Raises RunCancelled if ``cancelled()`` turns true."""
    state = Progress(plan.total, tally={s.name: {"tests": 0, "failed": 0} for s in plan.specs})

    def on_variant(variant: Variant, outcomes: list[Outcome]) -> None:
        for outcome in outcomes:
            entry = state.tally[outcome.target]
            entry["tests"] += 1
            entry["failed"] += 0 if outcome.diagnosis.passed else 1
        state.done += 1
        state.last = variant.id
        if on_progress:
            on_progress(state)
        if cancelled and cancelled():
            raise RunCancelled("The run was stopped")

    if on_progress:
        on_progress(state)
    run = run_suite(
        plan.suite, plan.specs, plan.variants, facts=plan.facts or None, on_variant=on_variant
    )
    return build_report(run)
