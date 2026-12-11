"""Optional clean-up of text extracted from PDFs (text clean-up ``v2``).

Real publications carry layout text that is not part of the content, and PDF text extraction
keeps it. Three things are repaired, each conservatively:

* **Ligatures.** Typeset PDFs often store "fi", "fl", "ff" as one character (U+FB00-FB06),
  so "Arti\\ufb01cial" does not match a search for "artificial". They are expanded.
* **Words hyphenated at a line break.** "trustwor-" + newline + "thy" becomes "trustworthy".
  Only a hyphen between two lower-case letters at the end of a line is removed; "800-" before
  "63" and "Self-" before "Assessment" are kept.
* **Running headers and footers.** A line among the first or last four lines of a page that
  recurs on at least half of the pages is removed. A line whose numbers change from page to page
  ("Page 21 of 40", "Page 22 of 40") counts as recurring only when one of its numbers follows
  the page order; content lines that differ only in their numbers ("Article 12", "Article 13",
  "Limit 10 mg", "Limit 20 mg") are kept. An edge line that holds only a number ("21") is
  removed only when it follows the
  page order: the number minus the page's position in the file is the same on at least half of
  the pages, as printed page numbers are. A number at a page edge that does not follow the page
  order (a table value, a list item) is kept. Lower-case roman numerals ("iv", "Page ii", the
  front matter) and rules of underscores at page edges are removed too. Short documents (fewer
  than four pages with text) are left alone.

Page numbers are unaffected: each page keeps its own text, only shortened. Version ``v1`` (the
default) applies none of this and reproduces every earlier index and result.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Literal

TextCleanup = Literal["v1", "v2"]

LIGATURES = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
    "\ufb05": "st",
    "\ufb06": "st",
}
_LIGATURE_RE = re.compile("[" + "".join(LIGATURES) + "]")
_HYPHEN_BREAK_RE = re.compile(r"(?<=[a-z])-\n(?=[a-z])")
_DIGITS_RE = re.compile(r"\d+")
_ARABIC_PAGE_RE = re.compile(r"^(?:page\s+)?(\d{1,4})$", re.IGNORECASE)
# A valid lower-case roman numeral up to 399 (front-matter page numbers), optionally "Page ".
_ROMAN_PAGE_RE = re.compile(
    r"^(?:[Pp]age\s+)?(?=[ivxlc])c{0,3}(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})$"
)
_RULE_RE = re.compile(r"^[_\-=—–\s]{8,}$")
EDGE_LINES = 4
MIN_PAGES = 4
REPEAT_SHARE = 0.5


def expand_ligatures(text: str) -> str:
    return _LIGATURE_RE.sub(lambda match: LIGATURES[match.group(0)], text)


def join_hyphenated_lines(text: str) -> str:
    return _HYPHEN_BREAK_RE.sub("", text)


def _key(line: str) -> str:
    return _DIGITS_RE.sub("#", line.strip().casefold())


def _edge_indices(lines: Sequence[str]) -> list[int]:
    filled = [index for index, line in enumerate(lines) if line.strip()]
    return sorted(set(filled[:EDGE_LINES] + filled[-EDGE_LINES:]))


def repeated_edge_lines(pages: Sequence[str]) -> set[str]:
    """Keys of lines that recur at the top or bottom of at least half of the pages: the same
    text, or the same words with a number that follows the page order (QA-006)."""
    with_text = [page for page in pages if page.strip()]
    if len(with_text) < MIN_PAGES:
        return set()
    # Per key: on how many pages the very same line recurs, and how many pages share each
    # "number minus page position" offset of the numbers in the line.
    same: Counter[tuple[str, str]] = Counter()
    offsets: dict[str, Counter[int]] = {}
    for position, page in enumerate(pages, start=1):
        if not page.strip():
            continue
        lines = page.split("\n")
        edge = {lines[index].strip() for index in _edge_indices(lines)}
        same.update({(_key(line), line.casefold()) for line in edge})
        for key, line in {(_key(line), line) for line in edge}:
            shifted = {int(number) - position for number in _DIGITS_RE.findall(line)[:4]}
            offsets.setdefault(key, Counter()).update(shifted)
    threshold = max(MIN_PAGES - 1, REPEAT_SHARE * len(with_text))
    repeated = {key for (key, _line), count in same.items() if count >= threshold}
    # A page counter ("Page 7 of 40"): the words recur and one number follows the page order.
    repeated |= {
        key
        for key, shared in offsets.items()
        if "#" in key and any(count >= threshold for count in shared.values())
    }
    return {key for key in repeated if key.strip("#")}


def page_number_offsets(pages: Sequence[str]) -> set[int]:
    """Offsets (printed number minus position in the file) shared by most pages' edge numbers."""
    with_text = [page for page in pages if page.strip()]
    if len(with_text) < MIN_PAGES:
        return set()
    counts: Counter[int] = Counter()
    for position, page in enumerate(pages, start=1):
        lines = page.split("\n")
        found = set()
        for index in _edge_indices(lines):
            match = _ARABIC_PAGE_RE.match(lines[index].strip())
            if match:
                found.add(int(match.group(1)) - position)
        counts.update(found)
    threshold = max(MIN_PAGES - 1, REPEAT_SHARE * len(with_text))
    return {offset for offset, count in counts.items() if count >= threshold}


def is_page_number(line: str, position: int, offsets: set[int]) -> bool:
    """A printed page number: arabic and in the page order, or a lower-case roman numeral."""
    match = _ARABIC_PAGE_RE.match(line)
    if match:
        return int(match.group(1)) - position in offsets
    return bool(_ROMAN_PAGE_RE.match(line))


def strip_edge_lines(
    page: str, repeated: set[str], position: int = 0, offsets: set[int] | None = None
) -> str:
    lines = page.split("\n")
    drop = set()
    for index in _edge_indices(lines):
        stripped = lines[index].strip()
        if (
            _key(stripped) in repeated
            or is_page_number(stripped, position, offsets or set())
            or _RULE_RE.match(stripped)
        ):
            drop.add(index)
    return "\n".join(line for index, line in enumerate(lines) if index not in drop).strip()


def clean_pdf_pages(pages: Sequence[str]) -> list[str]:
    """Apply the v2 clean-up to the text of every page of one PDF (order preserved)."""
    expanded = [expand_ligatures(page) for page in pages]
    repeated = repeated_edge_lines(expanded)
    offsets = page_number_offsets(expanded)
    return [
        join_hyphenated_lines(strip_edge_lines(page, repeated, position, offsets))
        for position, page in enumerate(expanded, start=1)
    ]


def clean_ocr_pages(
    raw_pages: Sequence[str], numbers: Sequence[int | None], read: Mapping[int, str]
) -> dict[int, str]:
    """The v2 clean-up of pages read by OCR, which have no text when ``clean_pdf_pages`` runs.

    Running headers, footers and page numbers are found on all pages together: the extracted
    text of the other pages and the OCR text of these. Only the OCR pages are changed, so the
    text of the other pages is the same as without OCR."""
    combined = [
        expand_ligatures(read[number]) if number is not None and number in read else text
        for number, text in zip(numbers, raw_pages, strict=True)
    ]
    repeated = repeated_edge_lines(combined)
    offsets = page_number_offsets(combined)
    return {
        number: join_hyphenated_lines(strip_edge_lines(text, repeated, position, offsets))
        for position, (number, text) in enumerate(zip(numbers, combined, strict=True), start=1)
        if number is not None and number in read
    }
