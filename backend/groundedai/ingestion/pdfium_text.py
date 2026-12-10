"""Page text from PDFium (``pypdfium2``), with footnote markers kept apart from the text.

PDFium is the PDF engine of Chrome. Compared with the pure-Python ``pypdf`` it is an order of
magnitude faster and inserts far fewer spurious spaces inside words ("t he", "S ecurity").

**Footnote markers.** A footnote reference is a small raised digit attached to the word or
number it annotates. Plain text extraction loses the raising, so "31 December 2027" followed by
footnote 1 becomes "31 December 20271" and "valid" followed by footnote 7 becomes "valid7": a
wrong year, a wrong number and a word that no longer matches. Here every digit whose glyph is
at most ``SUPERSCRIPT_MAX_HEIGHT`` of the preceding character's height and whose box sits clearly
above that character's baseline is written as the Unicode superscript digit ("2027¹", "valid⁷").
Nothing is removed: the marker stays visible, quotes stay faithful to the page, and the number
it was glued to is correct again. Unicode compatibility folding (NFKC) still reads "¹" as "1",
so older quotes written against glued text are still found.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from statistics import median

SUPERSCRIPTS = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
_MARKED = frozenset("⁰¹²³⁴⁵⁶⁷⁸⁹")
# List bullets drawn with the Symbol and Wingdings fonts come out as private-use characters,
# which text clean-up removes, and with them the list structure. They are written as "•".
PRIVATE_BULLETS = str.maketrans(
    {code: "•" for code in (0xF0B7, 0xF0A7, 0xF0A8, 0xF06E, 0xF071, 0xF076, 0xF0D8, 0xF0FC, 0xF0E0)}
)
# A superscript digit is at most this share of the height of the character it follows ...
SUPERSCRIPT_MAX_HEIGHT = 0.8
# ... and its box starts at least this share of that height above the character's bottom.
SUPERSCRIPT_MIN_RAISE = 0.2


@dataclass(frozen=True, slots=True)
class PdfiumPage:
    text: str
    footnote_markers: int


def page_text(page: object) -> PdfiumPage:
    """Text of one ``pypdfium2.PdfPage`` with superscript digits marked."""
    textpage = page.get_textpage()  # type: ignore[attr-defined]
    try:
        count = textpage.count_chars()
        text = textpage.get_text_range(0, count) if count > 0 else ""
        markers = 0
        # The character index and the text position agree unless the page has characters
        # outside the Basic Multilingual Plane; then markers are not looked for (safe default).
        if len(text) == count:
            text, markers = _mark_superscripts(textpage, text)
    finally:
        textpage.close()
    text = text.replace("\r\n", "\n").replace("\r", "\n").translate(PRIVATE_BULLETS)
    return PdfiumPage(text=text, footnote_markers=markers)


def _mark_superscripts(textpage: object, text: str) -> tuple[str, int]:
    chars = list(text)
    marked = 0
    boxes: dict[int, tuple[float, float, float, float]] = {}

    def box(index: int) -> tuple[float, float, float, float]:
        if index not in boxes:
            boxes[index] = textpage.get_charbox(index, loose=True)  # type: ignore[attr-defined]
        return boxes[index]

    reference: int | None = None  # the character a run of superscript digits is attached to
    last_reference: int | None = None  # ... of the last marked run ("considerations⁹ ¹⁰")
    for index, char in enumerate(text):
        if not char.isdigit() or not char.isascii():
            # "considerations⁹ ¹⁰" and "users).¹⁷, 18": a list of markers continues.
            if not (char in " ," and index > 0 and chars[index - 1] in _MARKED | {","}):
                last_reference = None
            reference = None
            continue
        if reference is None:
            previous = index - 1
            # The raw text breaks lines with "\r\n".
            crlf = previous >= 1 and text[previous - 1 : previous + 1] == "\r\n"
            before = previous - 1 if crlf else previous
            if previous >= 0 and text[previous] in " ,\n" and last_reference is not None:
                reference = last_reference  # a further marker after the first one ("²⁹,30")
            elif before >= 1 and text[previous] in " \n" and not text[before - 1].isspace():
                # Some PDFs set a space before the marker ("the MDR ³⁴", "class I. ²⁴"), or the
                # marker wraps to the next line: the character before the break is the
                # reference. Normal digits there are as tall as it and not raised, so they stay
                # as they are.
                reference = before - 1
            elif previous < 0 or text[previous].isspace():
                continue  # a marker is attached to what it annotates
            else:
                reference = previous
        _, ref_bottom, _, ref_top = box(reference)
        _, bottom, _, top = box(index)
        ref_height = ref_top - ref_bottom
        height = top - bottom
        if (
            ref_height > 0
            and 0 < height <= SUPERSCRIPT_MAX_HEIGHT * ref_height
            and bottom >= ref_bottom + SUPERSCRIPT_MIN_RAISE * ref_height
        ):
            chars[index] = char.translate(SUPERSCRIPTS)
            marked += 1
            last_reference = reference
        else:
            reference = index  # a normal digit: the next one is compared with it
    return "".join(chars), marked


# --- titles ---------------------------------------------------------------------------------

# A title is set at least this much larger than the running text of the cover page, and its
# lines (number, revision, name) do not differ by more than this.
TITLE_MIN_RAISE = 1.2
TITLE_MIN_SHARE = 0.6
TITLE_MAX_CHARS = 250
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
_DATE_LINE_RE = re.compile(
    rf"^(?:\d{{1,2}}\s+)?{_MONTH}\b\.?(?:\s+\d{{1,2}},?)?\s*(?:\d{{4}})?\b", re.I
)
# Titles that programs write: "untitled", "Microsoft Word - report.doc", "2020-3", "scan0001".
_POOR_TITLE_RE = re.compile(
    r"^(?:untitled|microsoft \w+ - .*|.*\.(?:docx?|pdf|indd|rtf|pptx?)|\S+|[\d\W_]*)$",
    re.IGNORECASE,
)


def cover_title(page: object) -> str | None:
    """The title on a cover page: the lines set in the largest type, down to the date or the
    running text. None when nothing on the page is clearly larger than the rest."""
    textpage = page.get_textpage()  # type: ignore[attr-defined]
    try:
        count = textpage.count_chars()
        text = textpage.get_text_range(0, count) if count > 0 else ""
        if not text or len(text) != count:
            return None
        lines: list[tuple[str, float]] = []
        heights: Counter[int] = Counter()
        start = 0
        for raw in text.split("\n"):
            line = " ".join(raw.split())
            boxes = [
                textpage.get_charbox(start + i, loose=True)
                for i, char in enumerate(raw)
                if not char.isspace()
            ]
            if boxes:
                height = median(top - bottom for _, bottom, _, top in boxes)
                lines.append((line, height))
                heights[round(height)] += len(boxes)
            start += len(raw) + 1
    finally:
        textpage.close()
    if len(heights) < 2:
        return None
    body = heights.most_common(1)[0][0]
    tallest = max(height for _, height in lines)
    if tallest < TITLE_MIN_RAISE * body:
        return None
    least = max(TITLE_MIN_RAISE * body, TITLE_MIN_SHARE * tallest)
    first = next(i for i, (_, height) in enumerate(lines) if height == tallest)
    title: list[str] = []
    for line, height in lines[first:]:
        if height < least or _DATE_LINE_RE.match(line):
            break
        title.append(line)
    joined = " ".join(title)
    return joined if len(joined.split()) >= 2 and len(joined) <= TITLE_MAX_CHARS else None


def document_title(metadata: str | None, cover: str | None) -> str | None:
    """The title from the file's metadata, or the one on the cover when the metadata has none,
    has one that a program made up, or has only a part of what the cover says."""
    stored = " ".join((metadata or "").split())
    if not cover:
        return stored or None
    words = set(re.findall(r"\w+", stored.casefold()))
    on_cover = set(re.findall(r"\w+", cover.casefold()))
    if not words or _POOR_TITLE_RE.match(stored) or words <= on_cover:
        return cover
    return stored
