"""Typed values and a strict check for whether a text states one.

The oracle never parses arbitrary text: it only asks "does this text state *this* value?" for a
value the suite defined. That keeps it independent of the systems it tests (which have their own
number readers) and makes every verdict explainable: the value was found at a character span, in
one of the unit's written forms, or it was not.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Unit:
    """A unit, the form used when DocStress writes it, and the forms it accepts when reading."""

    key: str
    written: str
    forms: tuple[str, ...]
    space: bool = True  # "40 °C" (True) or "40%" (False)


UNITS: dict[str, Unit] = {
    unit.key: unit
    for unit in (
        Unit("C", "°C", ("°C", "° C", "degrees Celsius", "degrees C", "deg C", "ºC")),
        Unit("F", "°F", ("°F", "° F", "degrees Fahrenheit", "degrees F", "deg F")),
        Unit("bar", "bar", ("bar",)),
        Unit("kPa", "kPa", ("kPa",)),
        Unit("psi", "psi", ("psi",)),
        Unit("kg", "kg", ("kg", "kilograms", "kilogram")),
        Unit("lb", "lb", ("lb", "lbs", "pounds", "pound")),
        Unit("mm", "mm", ("mm", "millimetres", "millimeters")),
        Unit("m", "m", ("m", "metres", "meters", "metre", "meter")),
        Unit("V", "V", ("V", "volts", "volt")),
        Unit("W", "W", ("W", "watts", "watt")),
        Unit("h", "hours", ("hours", "hour", "h", "hrs")),
        Unit("min", "minutes", ("minutes", "minute", "min")),
        Unit("month", "months", ("months", "month")),
        Unit("L/min", "L/min", ("L/min", "l/min", "litres per minute", "liters per minute")),
        Unit("dB(A)", "dB(A)", ("dB(A)", "dBA", "dB (A)")),
        Unit("%", "%", ("%", " percent", " per cent"), space=False),
        Unit("s", "seconds", ("seconds", "second", "s", "sec")),
        Unit("day", "days", ("days", "day")),
        Unit("week", "weeks", ("weeks", "week")),
        Unit("GB", "GB", ("GB", "gigabytes", "gigabyte")),
        Unit("rpm", "rpm", ("rpm", "revolutions per minute", "r/min")),
        Unit("mL", "mL", ("mL", "ml", "millilitres", "milliliters")),
        Unit("Wh", "Wh", ("Wh", "watt-hours", "watt hours", "watt-hour")),
        Unit("km", "km", ("km", "kilometres", "kilometers", "kilometre", "kilometer")),
        Unit("km/h", "km/h", ("km/h", "kilometres per hour", "kilometers per hour", "kph")),
    )
}


def format_number(number: float) -> str:
    """40.0 -> "40", 2.5 -> "2.5", 1200.0 -> "1200" (no thousands separator)."""
    if float(number).is_integer():
        return str(int(number))
    return f"{number:.6f}".rstrip("0").rstrip(".")


@dataclass(frozen=True, slots=True)
class Value:
    number: float
    unit: str

    def __post_init__(self) -> None:
        if self.unit not in UNITS:
            raise ValueError(f"Unknown unit {self.unit!r}; known: {', '.join(sorted(UNITS))}")

    @property
    def text(self) -> str:
        unit = UNITS[self.unit]
        separator = " " if unit.space else ""
        return f"{format_number(self.number)}{separator}{unit.written}"

    def to_dict(self) -> dict[str, float | str]:
        return {"number": self.number, "unit": self.unit}

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> Value:
        number = data["number"]
        if not isinstance(number, int | float):
            raise TypeError("value.number must be a number")
        return cls(float(number), str(data["unit"]))


def _number_forms(number: float) -> list[str]:
    base = format_number(number)
    forms = [base]
    if float(number).is_integer():
        forms += [f"{base}.0", f"{base}.00"]
        if abs(number) >= 1000:
            forms.append(f"{int(number):,}")
    return forms


_PATTERNS: dict[Value, re.Pattern[str]] = {}


def value_pattern(value: Value) -> re.Pattern[str]:
    """A pattern for the value in any accepted number and unit form.

    The number may not continue a longer number ("140 °C" does not state 40 °C, "40.5" does not
    state 40) and the unit may not continue a longer word ("6 barrels" is not 6 bar).
    """
    if value not in _PATTERNS:
        numbers = "|".join(re.escape(form) for form in _number_forms(value.number))
        units = "|".join(
            re.escape(form).replace(r"\ ", r"\s*")
            for form in sorted(UNITS[value.unit].forms, key=len, reverse=True)
        )
        _PATTERNS[value] = re.compile(
            rf"(?<![\d.,])(?:{numbers})(?![\d]|[.,]\d)\s*-?\s*(?:{units})(?![A-Za-z])"
        )
    return _PATTERNS[value]


def find_value(text: str, value: Value) -> list[tuple[int, int]]:
    """Character spans where ``text`` states ``value``."""
    return [match.span() for match in value_pattern(value).finditer(text)]


def states(text: str, value: Value) -> bool:
    return bool(value_pattern(value).search(text))


# Another way of writing a value that a careful reader treats as identical. Every form here is
# also accepted by ``states``, so a target that copies the document's wording is never marked
# wrong for it. Units without a natural second form are restated with a decimal (8 -> 8.0 bar);
# months, weeks and days have neither, so their facts get no unit_restate variant.
_RESTATED_UNITS = {
    "C": "degrees Celsius",
    "F": "degrees Fahrenheit",
    "kg": "kilograms",
    "lb": "pounds",
    "mm": "millimetres",
    "m": "metres",
    "V": "volts",
    "W": "watts",
    "h": "h",
    "min": "min",
    "L/min": "litres per minute",
    "dB(A)": "dBA",
    "%": " percent",
    "s": "s",
    "GB": "gigabytes",
    "rpm": "revolutions per minute",
    "mL": "millilitres",
    "Wh": "watt-hours",
    "km": "kilometres",
    "km/h": "kilometres per hour",
}
_DECIMAL_UNITS = frozenset({"bar", "kPa", "psi"})


def restated(value: Value) -> str | None:
    number = format_number(value.number)
    if value.unit in _RESTATED_UNITS:
        unit = _RESTATED_UNITS[value.unit]
        return f"{number}{unit}" if unit.startswith(" ") else f"{number} {unit}"
    if value.unit in _DECIMAL_UNITS and float(value.number).is_integer():
        return f"{number}.0 {UNITS[value.unit].written}"
    return None
