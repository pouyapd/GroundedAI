"""The measuring script behind gate criteria T10 and T11: what counts as found, and as noise."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

from groundedai.comparison.editions import Change

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "eval_editions.py"


@pytest.fixture(scope="module")
def script() -> Any:
    spec = importlib.util.spec_from_file_location("eval_editions", SCRIPT)
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _change(old: str, new: str, old_pages: tuple[int, ...], new_pages: tuple[int, ...]) -> Change:
    kind: Any = "modified" if old and new else "added" if new else "removed"
    return Change(kind, old, new, old_pages, new_pages, 0.5, ())


MODIFIED = {
    "type": "modified",
    "old_quote": "reported within 15 days of the event",
    "old_page": 3,
    "new_quote": "reported within 10 days of the event",
    "new_page": 4,
}


def test_a_change_is_found_only_with_both_wordings_and_the_right_pages(script: Any) -> None:
    right = _change(
        "Incidents are reported within 15 days of the event.",
        "Incidents are reported within 10 days of the event.",
        (3,),
        (4,),
    )
    assert script.locate(MODIFIED, [right]) == (True, True, 0)
    wrong_page = _change(right.old_text, right.new_text, (3,), (7,))
    assert script.locate(MODIFIED, [wrong_page]) == (True, False, 0)
    # The new wording reported as an addition, the old one nowhere: not found.
    half = _change("", right.new_text, (), (4,))
    assert script.locate(MODIFIED, [half]) == (False, False, None)
    # Reported as a removal and an addition: found.
    assert script.locate(MODIFIED, [half, _change(right.old_text, "", (3,), ())])[:2] == (
        True,
        True,
    )
    other = _change("Records are kept by the manufacturer.", "Records are kept.", (3,), (4,))
    assert script.locate(MODIFIED, [other]) == (False, False, None)


def test_layout_is_noise_and_content_is_not(script: Any) -> None:
    old = ["Guidance on widgets\nMarch 2019", "Running head\nWidgets are safe.", "Running head"]
    new = [
        "Guidance on widgets\nJune 2020 rev.1",
        "Running head\nWidgets are safe and clean.",
        "Running head",
        "Running head",
    ]

    def noise(old_text: str, new_text: str, old_pages: Any = (2,), new_pages: Any = (2,)) -> Any:
        return script.noise(_change(old_text, new_text, old_pages, new_pages), old, new)

    assert noise("12", "") == "page number"
    assert noise("", "Scope ........ 4") == "contents line"
    assert noise("Widgets are safe", "Widgets are  safe.") == "same words"
    assert noise("", "Running head") == "running header or footer"
    assert noise("Widgets are safe.", "") == "stands in the other edition too"
    assert noise("March 2019", "June 2020 rev.1", (1,), (1,)) == "cover line"
    assert noise("Widgets are safe.", "Widgets are safe and clean.") is None
    assert noise("10 20 30", "10 25 30") is None  # a row of a table, not a page number
