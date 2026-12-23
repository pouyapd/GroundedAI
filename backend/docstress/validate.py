"""Self-check: run the planted-bug targets and compare DocStress's findings with the plants.

For every planted target and every test, the expected outcome is known from the ground truth
(see :mod:`docstress.targets.planted`). The check passes only when DocStress fails exactly the
predicted tests, attributes each of them to the planted stage, and passes every other test.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from docstress.edits import ORIGINAL, Variant, generate_variants, prepare
from docstress.model import Suite
from docstress.runner import TargetSpec, run_prepared
from docstress.targets.planted import PREDICTIONS, predicted_failures


@dataclass(slots=True)
class PlantCheck:
    target: str
    stage: str
    tests: int = 0
    predicted: int = 0
    detected: int = 0  # predicted failures found and attributed to the planted stage
    missed: list[str] = field(default_factory=list)
    misattributed: list[str] = field(default_factory=list)
    false_alarms: list[str] = field(default_factory=list)
    attributed: Counter[str] = field(default_factory=Counter)

    @property
    def ok(self) -> bool:
        return not (self.missed or self.misattributed or self.false_alarms) and self.predicted > 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "target": self.target,
            "stage": self.stage,
            "tests": self.tests,
            "predicted": self.predicted,
            "detected": self.detected,
            "missed": self.missed,
            "misattributed": self.misattributed,
            "false_alarms": self.false_alarms,
            "ok": self.ok,
        }


def validate(suite: Suite, variants: list[Variant] | None = None) -> list[PlantCheck]:
    chosen = [ORIGINAL, *(variants if variants is not None else generate_variants(suite))]
    checks = {name: PlantCheck(name, stage) for name, (stage, _) in PREDICTIONS.items()}
    for variant in chosen:
        prepared = prepare(suite, variant)
        for name, check in checks.items():
            must_fail = predicted_failures(name, prepared)
            spec = TargetSpec(name)
            for result in run_prepared(prepared, spec.build, name):
                check.tests += 1
                key = f"{variant.id}::{result.question.id}"
                predicted = result.question.id in must_fail
                failed = not result.diagnosis.passed
                check.predicted += predicted
                if failed:
                    check.attributed[str(result.diagnosis.failed_stage)] += 1
                if predicted and not failed:
                    check.missed.append(key)
                elif failed and not predicted:
                    check.false_alarms.append(key)
                elif predicted and failed:
                    if (
                        result.diagnosis.failed_stage == check.stage
                        and result.diagnosis.attribution == "exact"
                    ):
                        check.detected += 1
                    else:
                        check.misattributed.append(f"{key} -> {result.diagnosis.failed_stage}")
    return list(checks.values())


def format_checks(checks: list[PlantCheck]) -> str:
    lines = [
        f"{'planted target':<20} {'stage':<11} {'tests':>5} {'planted':>8} {'found':>6}  result"
    ]
    for c in checks:
        problems = len(c.missed) + len(c.misattributed) + len(c.false_alarms)
        lines.append(
            f"{c.target:<20} {c.stage:<11} {c.tests:>5} {c.predicted:>8} {c.detected:>6}  "
            + ("ok" if c.ok else f"FAILED ({problems} problems)")
        )
        for label, items in (
            ("missed", c.missed),
            ("misattributed", c.misattributed),
            ("false alarm", c.false_alarms),
        ):
            lines.extend(f"    {label}: {item}" for item in items[:5])
    return "\n".join(lines)
