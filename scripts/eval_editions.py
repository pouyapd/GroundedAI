"""Measure the edition comparison against a hand-made list of changes (``editions.jsonl``).

    python scripts/eval_editions.py evaluation/datasets/groundedai-regdocs-dev-v2 --out report.json

* **Found.** A listed change counts as found when one reported change holds its wording: at
  least :data:`FOUND` of the words of ``new_quote`` in order on the new side (for a removed
  passage, of ``old_quote`` on the old side). For a modified passage with both quotes, the old
  side must hold the old wording as well, or the old wording must be reported as removed.
  *With the right page* means that the page of the quote is among the pages of that change.
* **Noise.** A reported change is layout noise when it is made of text that did not change:
  a running header or footer, a page number, a contents line, a cover line that holds only the
  title, the edition or the date, or text that stands word for word in the other edition too
  (spaces, hyphens and footnote markers ignored). These rules are written here, separately from
  the rules the comparison uses to leave such text out. Everything else is printed with
  ``--list`` so it can be checked by eye.

Changes that only concern footnote numbers are reported by the application in a list of their
own; they are counted apart and are neither changes nor noise here.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from groundedai.comparison.editions import Change, compare  # noqa: E402
from groundedai.ingestion.parsers import parse_document  # noqa: E402

FOUND = 0.8
APART = ("footnote_number", "abbreviation")  # reported in lists of their own
MAX_PAGES, MAX_CHARS = 2000, 20_000_000
_MARKER_RE = re.compile("[⁰¹²³⁴⁵⁶⁷⁸⁹]+")
_MONTHS = "january february march april may june july august september october november december"
_EDITION_WORDS = "rev revision version edition draft final date updated published"
_DATE_WORDS = frozenset(f"{_MONTHS} {_EDITION_WORDS}".split())


def words(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", _MARKER_RE.sub("", text)).casefold()
    return re.findall(r"\w+", text)


def squashed(text: str) -> str:
    return "".join(words(text))


def holds(quote: str, text: str) -> float:
    """The share of the quote's characters found in order in the text."""
    a, b = squashed(quote), squashed(text)
    if not a:
        return 1.0
    if a in b:
        return 1.0
    blocks = SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()
    return sum(block.size for block in blocks if block.size >= 4) / len(a)


def locate(label: dict[str, Any], changes: list[Change]) -> tuple[bool, bool, int | None]:
    """(found, with the right pages, index of the change)"""
    side = "old" if label["type"] == "removed" else "new"
    best: tuple[bool, bool, int | None] = (False, False, None)
    for index, change in enumerate(changes):
        if holds(label[f"{side}_quote"], getattr(change, f"{side}_text")) < FOUND:
            continue
        page_ok = label[f"{side}_page"] in getattr(change, f"{side}_pages")
        if label["type"] == "modified" and label["old_quote"]:
            if holds(label["old_quote"], change.old_text) >= FOUND:
                page_ok = page_ok and label["old_page"] in change.old_pages
            else:
                removed = [
                    item for item in changes if holds(label["old_quote"], item.old_text) >= FOUND
                ]
                if not removed:
                    continue
                page_ok = page_ok and any(label["old_page"] in item.old_pages for item in removed)
        if not best[0] or (page_ok and not best[1]):
            best = (True, page_ok, index)
    return best


def noise(change: Change, old: list[str], new: list[str]) -> str | None:
    """Why a reported change is only layout, or None."""
    sides = [
        (change.old_text, old, new, change.old_pages),
        (change.new_text, new, old, change.new_pages),
    ]
    present = [side for side in sides if side[0].strip()]
    texts = [words(text) for text, *_ in present]
    if all(all(word.isdigit() for word in items) for items in texts):
        tables = any(len(items) > 1 for items in texts)
        return None if tables else "page number"
    if any(re.search(r"(?:\.\s?){4,}", text) for text, *_ in present):
        return "contents line"
    if len(present) == 2 and squashed(present[0][0]) == squashed(present[1][0]):
        return "same words"
    for text, own, other, _ in present:
        lines = Counter(squashed(line) for page in own for line in page.splitlines())
        if len(text) < 120 and lines[squashed(text)] >= 3:
            return "running header or footer"
        if len(present) == 1 and squashed(text) in squashed(" ".join(other)):
            return "stands in the other edition too"
    if all(pages and max(pages) == 1 for *_, pages in present):
        cover = set(words(old[0])) & set(words(new[0]))
        if all(
            word.isdigit() or word in _DATE_WORDS or word in cover
            for items in texts
            for word in items
        ):
            return "cover line"
    return None


def evaluate(dataset: Path, show: bool) -> dict[str, Any]:
    labels = [
        json.loads(line)
        for line in (dataset / "editions.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    manifest = json.loads((dataset / "manifest.json").read_text(encoding="utf-8"))
    files = {item["key"]: item["file"] for item in manifest["documents"]}
    pairs = sorted({(label["old_doc"], label["new_doc"]) for label in labels})
    report: dict[str, Any] = {"dataset": dataset.name, "pairs": []}
    for old_id, new_id in pairs:
        pages = []
        for document in (old_id, new_id):
            path = dataset / files[document]
            # As the application reads stored files for a comparison.
            parsed = parse_document(
                path.read_bytes(),
                path.suffix.lower(),
                max_pages=MAX_PAGES,
                max_chars=MAX_CHARS,
                cleanup="v2",
                engine="pdfium",
            )
            pages.append([(page.number, page.text) for page in parsed.pages])
        started = time.perf_counter()
        result = compare(*pages)
        seconds = time.perf_counter() - started
        changes = [change for change in result.changes if change.kind not in APART]
        texts = [[text for _, text in side] for side in pages]
        verdicts = [noise(change, *texts) for change in changes]
        rows = []
        for label in labels:
            if (label["old_doc"], label["new_doc"]) != (old_id, new_id):
                continue
            found, page_ok, index = locate(label, changes)
            rows.append(
                {
                    "id": label["id"],
                    "type": label["type"],
                    "official": label["official"],
                    "found": found,
                    "page_correct": page_ok,
                    "change": index,
                }
            )
        official = [row for row in rows if row["official"]]
        quiet = sum(1 for verdict in verdicts if verdict is None)
        report["pairs"].append(
            {
                "old": old_id,
                "new": new_id,
                "seconds": round(seconds, 2),
                "counts": result.counts(),
                "truncated": result.truncated,
                "listed": len(rows),
                "listed_found": sum(row["found"] for row in rows),
                "listed_found_right_page": sum(row["page_correct"] for row in rows),
                "official": len(official),
                "official_found_right_page": sum(row["page_correct"] for row in official),
                "reported": len(changes),
                "not_noise": quiet,
                "not_noise_share": round(quiet / len(changes), 4) if changes else None,
                "noise": dict(Counter(verdict for verdict in verdicts if verdict)),
                "labels": rows,
            }
        )
        if show:
            matched = {row["change"] for row in rows if row["found"]}
            for row in rows:
                if not row["page_correct"]:
                    print("NOT FOUND" if not row["found"] else "WRONG PAGE", row["id"])
            for index, (change, verdict) in enumerate(zip(changes, verdicts, strict=True)):
                mark = verdict or ("listed" if index in matched else "not listed")
                print(
                    f"\n[{index}] {mark} | {change.kind} p{change.old_pages}->p{change.new_pages}"
                )
                print(f"  - {change.old_text[:260]}\n  + {change.new_text[:260]}")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--list", action="store_true", help="print every reported change")
    args = parser.parse_args()
    report = evaluate(args.dataset, args.list)
    for pair in report["pairs"]:
        print(
            f"\n{pair['old']} -> {pair['new']} ({pair['seconds']} s)\n"
            f"  changes the document lists itself, found on the right page (T10): "
            f"{pair['official_found_right_page']} of {pair['official']}\n"
            f"  all listed changes: found {pair['listed_found']} of {pair['listed']}, "
            f"right page {pair['listed_found_right_page']}\n"
            f"  reported changes that are not layout noise (T11): {pair['not_noise']} of "
            f"{pair['reported']} = {pair['not_noise_share']}  {pair['noise'] or ''}"
        )
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
