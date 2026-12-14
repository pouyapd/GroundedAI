"""Compare two editions of a document: which passages were added, removed or changed, and where.

The comparison works on sentences, not on retrieved passages, so it does not depend on what a
question happens to retrieve. Steps:

1. **Layout lines are left out.** A short line that recurs on at least
   :data:`BOILERPLATE_SHARE` of a document's pages (at least three), with its digits ignored, is a
   running header or footer ("MDCG 2019-9 Rev.1", "Page 3 of 24", "4(24)"). Table-of-contents
   lines (dot leaders) are left out too. Each edition is cleaned with its own pages, so a header
   that names the revision does not show up as a change.
2. **Sentences across pages.** Each page is split into sentences; a sentence cut by a page break
   is joined again, so repagination alone produces no change. A sentence keeps the pages it
   starts and ends on. Footnotes printed between the two halves are read after the text.
3. **Alignment.** The two sentence sequences are aligned with :class:`difflib.SequenceMatcher`
   on their words (case, punctuation, quote and dash forms ignored). Inside a replaced block,
   sentences are paired when their words are at least :data:`PAIR_SIMILARITY` alike
   ("modified"). What is left over is compared once more regardless of its place, so a passage
   that moved and changed is one change; the rest are "added" or "removed". A sentence that only
   moved, or that now stands inside a longer one, is counted, not reported. Consecutive added
   (or removed) sentences form one change.
4. **Signals.** Each change lists what a reviewer should look at first: figures, units, limits,
   conditions, obligation words ("should" / "shall"), negations, who acts and what is done,
   device classes and references. How sentences are read and flagged is in
   :mod:`groundedai.comparison.wording`.

Footnote markers. Text read with PDFium marks footnote references as superscripts ("2027¹"):
they are left out of the comparison, so renumbered footnotes are not reported, and a plain
number that differs is always a figure ("31 December 2027" -> "2028"), never taken for a
marker. A line that starts with the number of a marker on the same page is a footnote body and
is compared as its own sentence. Text without superscripts (pypdf, plain text) falls back to
recognising markers by position (glued to a word, between a word and punctuation), and differences
made only of such numbers are listed apart as "footnote_number".

Section numbers. A heading number that stands alone on its line ("11." above "Annex III") is
read with its heading. A change made only of a different or missing leading section number
("11. Annex III" -> "Annex III", "3.2 Scope" -> "3.3 Scope") is listed apart as "numbering".
Any other difference in digits is a change.

Abbreviations. A revision often writes a term as the abbreviation it defines ("medical device
software" -> "MDSW"). A change made of nothing else is listed apart as "abbreviation".

Limits: the comparison is textual. It reports what changed in the wording and points at
changes that often matter; it does not decide whether a change matters for a given device, and
a change in meaning expressed with the same words (a changed table layout, a figure) is not
seen. Tables are compared as the text the PDF extraction gives.
"""

from __future__ import annotations

import re
import time
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Literal

from groundedai.comparison.wording import (
    SUPERSCRIPT_RUN_RE,
    is_number,
    signals,
    squashed,
    tokens,
)
from groundedai.core.quantities import MONTHS
from groundedai.core.text import (
    abbreviations,
    normalize_whitespace,
    split_sentences,
)

ChangeKind = Literal["added", "removed", "modified", "footnote_number", "abbreviation", "numbering"]

BOILERPLATE_SHARE = 0.3
BOILERPLATE_MIN_PAGES = 3
BOILERPLATE_MAX_CHARS = 120
EDGE_LINES = 3
PAIR_SIMILARITY = 0.5
# Two passages in different places are the same one, changed, only when they are more alike.
MOVED_SIMILARITY = 0.6
MOVED_MIN_WORDS = 6
# A shorter added or removed sentence (a heading, a figure label, a cover line) is not reported
# when the same words stand as often at the corresponding place of the other edition, within
# this many sentences: the text was only cut or read in a different order. Never with digits.
NEARBY_SENTENCES = 8
# An uncommon word stands in at most this many left-over sentences (or 1% of them).
UNCOMMON_IN = 25
UNCOMMON_SHARED = 2
MAX_GROUP_CHARS = 1500
# Work limits: a comparison must stay cheap whatever two documents it is given.
MAX_SENTENCES = 6000  # per edition; longer documents are refused
FULL_PAIRING_LIMIT = 40_000  # sentence pairs scored exhaustively in one replaced block
PAIR_WINDOW = 12  # larger blocks: each sentence is scored against nearby sentences only
PAIRING_SECONDS = 10.0  # after this, unpaired sentences are listed as added and removed

_LEADER_RE = re.compile(r"(?:\.\s?){4,}|…{2,}|_{4,}")
_DIGITS_RE = re.compile(r"\d+")
# A table-of-contents line once its dot leaders are lost: a title that ends in a page number.
_TOC_LINE_RE = re.compile(r"\S.*\s\d{1,3}$")
_CONTENTS_HEADING_RE = re.compile(r"^(table of contents|contents|index)\b", re.IGNORECASE)
TOC_MIN_LINES = 5
TOC_SHARE = 0.5
_SUPERSCRIPT_DIGITS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
# A footnote body: a line that starts with a number, then a capital or an opening quote; the
# number may stand on a line of its own.
_BODY_LINE_RE = re.compile(r"(?m)^(\d{1,3})[ \n](?=[A-Z“\"(])")
_SECTION_NUMBER_RE = re.compile(r"^(?:\d{1,3}\.(?:\d{1,3}\.?)*|[IVX]{1,5}\.)$")
_LEADING_NUMBER_RE = re.compile(r"^\s*(?:\d{1,3}\.(?:\d{1,3}\.?)*|[IVX]{1,5}\.)\s+(?=\S)")
_SENTENCE_END = (".", "!", "?", ":", ";", '"', "”", ")")
# Words of an edition label ("Rev.1", "June 2025", "revision 1 changes"): a change made only of
# these, digits and words of the other edition's cover pages is the edition's label, not content.
LABEL_WORDS = frozenset(
    {month.casefold() for month in MONTHS}
    | {"rev", "revision", "version", "edition", "draft", "final", "update", "updated", "changes"}
)
COVER_PAGES = 2
COVER_MAX_WORDS = 20
_YEAR_RE = re.compile(r"^(19|20|21)\d\d$")


class ComparisonTooLarge(ValueError):
    """An edition has more sentences than one comparison may align."""

    def __init__(self, sentences: int):
        super().__init__(f"{sentences} sentences; at most {MAX_SENTENCES} per edition")
        self.sentences = sentences


@dataclass(frozen=True, slots=True)
class Sentence:
    page: int | None
    text: str
    words: tuple[str, ...]
    last_page: int | None = None  # when it ends on a later page


@dataclass(frozen=True, slots=True)
class Change:
    kind: ChangeKind
    old_text: str
    new_text: str
    old_pages: tuple[int, ...]
    new_pages: tuple[int, ...]
    similarity: float
    signals: tuple[str, ...]

    @property
    def old_page(self) -> int | None:
        return self.old_pages[0] if self.old_pages else None

    @property
    def new_page(self) -> int | None:
        return self.new_pages[0] if self.new_pages else None


@dataclass(frozen=True, slots=True)
class Comparison:
    changes: tuple[Change, ...]
    old_sentences: int
    new_sentences: int
    unchanged: int
    moved: int
    edition_labels: int = 0
    # True when the pairing time ran out: some changed sentences are listed as removed and added.
    truncated: bool = False
    old_layout_lines: tuple[str, ...] = field(default_factory=tuple)
    new_layout_lines: tuple[str, ...] = field(default_factory=tuple)

    def counts(self) -> dict[str, int]:
        counter = Counter(change.kind for change in self.changes)
        kinds: tuple[ChangeKind, ...] = (
            "added",
            "removed",
            "modified",
            "footnote_number",
            "abbreviation",
            "numbering",
        )
        return {kind: counter.get(kind, 0) for kind in kinds}


Page = tuple[int | None, str]


def _superscript_markers(pages: Sequence[Page]) -> frozenset[str]:
    """The footnote numbers an edition marks as superscripts (empty without PDFium text)."""
    return frozenset(
        run.translate(_SUPERSCRIPT_DIGITS)
        for _, text in pages
        for run in SUPERSCRIPT_RUN_RE.findall(text)
    )


def _split_footnote_bodies(text: str, markers: frozenset[str]) -> str:
    """A blank line before each footnote body (a line starting with the number of a superscript
    marker of the edition), so the body is not read as part of the sentence above it, such as a
    table heading. A body can be printed on the page after its marker."""
    if not markers:
        return text
    return _BODY_LINE_RE.sub(
        lambda match: "\n" + match.group(0) if match.group(1) in markers else match.group(0),
        text,
    )


def _line_key(line: str) -> str:
    return _DIGITS_RE.sub("#", " ".join(tokens(line)))


def _edge_lines(text: str) -> list[str]:
    """The first and last EDGE_LINES lines of a page: where running headers and footers are."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) <= 2 * EDGE_LINES:
        return lines
    return lines[:EDGE_LINES] + lines[-EDGE_LINES:]


def layout_lines(pages: Sequence[Page]) -> set[str]:
    """Keys of short lines that recur on many pages: running headers, footers, page numbers."""
    with_text = [text for _, text in pages if text.strip()]
    if len(with_text) < BOILERPLATE_MIN_PAGES:
        return set()
    seen: Counter[str] = Counter()
    for text in with_text:
        keys = {_line_key(line) for line in _edge_lines(text) if len(line) <= BOILERPLATE_MAX_CHARS}
        seen.update(key for key in keys if key)
    needed = max(BOILERPLATE_MIN_PAGES, round(BOILERPLATE_SHARE * len(with_text)))
    return {key for key, count in seen.items() if count >= needed}


def _is_contents_page(lines: Sequence[str]) -> bool:
    """Mostly "title ... page number" lines, and named as contents or drawn with dot leaders, so
    a page of limits whose lines end in figures is not mistaken for one."""
    listed = sum(1 for line in lines if _TOC_LINE_RE.match(line))
    if listed < TOC_MIN_LINES or listed < TOC_SHARE * len(lines):
        return False
    named = any(_CONTENTS_HEADING_RE.match(line) for line in lines[: EDGE_LINES + 2])
    return named or sum(1 for line in lines if _LEADER_RE.search(line)) >= TOC_MIN_LINES


def _clean_page(text: str, layout: set[str]) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if _is_contents_page(lines):
        return ""
    kept = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or _LEADER_RE.search(stripped):
            continue
        if len(stripped) <= BOILERPLATE_MAX_CHARS and _line_key(stripped) in layout:
            continue
        kept.append(stripped)  # lines of figures only (table rows) are content
    return "\n".join(kept)


def _without_bodies(text: str, markers: frozenset[str]) -> tuple[str, str]:
    """(the running text of a page, its footnotes): the footnotes are the lines from the first
    footnote body on, when every numbered body after it counts up. A page where something else
    follows a footnote keeps its order."""
    if not markers:
        return text, ""
    bodies = [match for match in _BODY_LINE_RE.finditer(text) if match.group(1) in markers]
    for position, first in enumerate(bodies):
        numbers = [int(match.group(1)) for match in bodies[position:]]
        rest = text[first.start() :]
        if numbers == list(range(numbers[0], numbers[0] + len(numbers))) and not re.search(
            r"(?m)^\s*[•▪◦·‣\-–]\s", rest
        ):
            return text[: first.start()].rstrip(), rest
    return text, ""


def sentences(pages: Sequence[Page], layout: set[str] | None = None) -> list[Sentence]:
    """The document's sentences in reading order, each with the pages it starts and ends on;
    the footnotes of a page follow the sentence that runs on from it."""
    layout = layout_lines(pages) if layout is None else layout
    markers = _superscript_markers(pages)
    units: list[tuple[int | None, int | None, str]] = []
    notes: list[tuple[int | None, int | None, str]] = []
    for number, text in pages:
        running, footnotes = _without_bodies(_clean_page(text, layout), markers)
        parts = split_sentences(_split_footnote_bodies(running, markers))
        if units and parts and not units[-1][2].endswith(_SENTENCE_END) and parts[0][:1].islower():
            page, _, previous = units[-1]
            units[-1] = (page, number, f"{previous} {parts[0]}")
            parts = parts[1:]
        units.extend(notes)
        notes = []
        units.extend((number, number, part) for part in parts)
        notes = [
            (number, number, part)
            for part in split_sentences(_split_footnote_bodies(footnotes, markers))
        ]
    units.extend(notes)
    units = _with_section_numbers(units)
    result = []
    for page, last, text in units:
        words = tokens(text)
        if words:
            result.append(
                Sentence(page, normalize_whitespace(text), words, last if last != page else None)
            )
    return result


def _with_section_numbers(
    units: list[tuple[int | None, int | None, str]],
) -> list[tuple[int | None, int | None, str]]:
    """A section number on its own ("11.", "3.2.") joins the heading that follows it on the
    same page, so that a renumbered heading is one sentence and not a lone number."""
    joined: list[tuple[int | None, int | None, str]] = []
    pending: tuple[int | None, int | None, str] | None = None
    for unit in units:
        if pending is not None:
            if unit[0] == pending[0] and unit[2][:1].isupper():
                unit = (pending[0], unit[1], f"{pending[2].strip()} {unit[2]}")
            else:
                joined.append(pending)
            pending = None
        if _SECTION_NUMBER_RE.match(unit[2].strip()):
            pending = unit
        else:
            joined.append(unit)
    if pending is not None:
        joined.append(pending)
    return joined


def _numbering_only(old: Sentence, new: Sentence) -> bool:
    """The two differ only in a leading section number ("11. Annex III" -> "Annex III")."""
    old_rest = _LEADING_NUMBER_RE.sub("", old.text, count=1)
    new_rest = _LEADING_NUMBER_RE.sub("", new.text, count=1)
    if old_rest == old.text and new_rest == new.text:
        return False
    return bool(tokens(old_rest)) and tokens(old_rest) == tokens(new_rest)


def _on_cover(unit: Sentence) -> bool:
    return unit.page is not None and unit.page <= COVER_PAGES


def _names_an_edition(words: Iterable[str]) -> bool:
    return any(word in LABEL_WORDS or _YEAR_RE.match(word) for word in words)


def _label_only(
    old: Sentence,
    new: Sentence,
    old_cover: frozenset[str] = frozenset(),
    new_cover: frozenset[str] = frozenset(),
) -> bool:
    """The two wordings differ only in an edition label on the cover ("March 2019" -> "June
    2020 rev.1"). A change of figures in the body ("15 days" -> "10 days") is never a label.

    A word that only one wording has may also be one the other edition prints on its title page
    (the cover line "Guidance ... October 2019" becoming "MDCG 2019-11 Rev.1 Guidance ..."); a
    word found on neither title page, such as a changed subject, is content."""
    if not (_on_cover(old) and _on_cover(new)):
        return False
    old_words, new_words = Counter(old.words), Counter(new.words)
    gone, came = old_words - new_words, new_words - old_words
    differ = gone + came

    def label(word: str, other_cover: frozenset[str]) -> bool:
        return word.isdigit() or word in LABEL_WORDS or word in other_cover

    return (
        bool(differ)
        and all(label(word, new_cover) for word in gone)
        and all(label(word, old_cover) for word in came)
        and _names_an_edition(differ)
    )


# A footnote body printed at the foot of a page: "17 Where MDSW is intended ...".
_FOOTNOTE_BODY_RE = re.compile(r"^(\d{1,3})\s+[A-Z“\"(]")
MAX_FOOTNOTE = 400


def _footnote_numbers(units: Sequence[Sentence]) -> frozenset[str]:
    """Numbers that start a footnote body in an edition."""
    return frozenset(
        match.group(1) for unit in units if (match := _FOOTNOTE_BODY_RE.match(unit.text))
    )


# Words after which a number is a quantity or a reference ("is 30", "Article 10", "within 15"),
# never a footnote marker.
_NOT_BEFORE_MARKER = frozenset(
    [
        "article",
        "annex",
        "rule",
        "section",
        "chapter",
        "appendix",
        "table",
        "figure",
        "step",
        "class",
        "note",
        "page",
        "version",
        "rev",
        "edition",
        "paragraph",
        "point",
        "item",
        "recital",
        "is",
        "are",
        "be",
        "was",
        "were",
        "of",
        "than",
        "to",
        "at",
        "by",
        "within",
        "least",
        "most",
        "maximum",
        "minimum",
        "limit",
        "from",
        "and",
        "or",
        "under",
        "in",
        "on",
        "for",
        "every",
        "about",
        "approximately",
        "over",
        "below",
        "above",
        "up",
        "after",
        "before",
    ]
)


def _marker_at(text: str, number: str) -> bool:
    """The number stands where a footnote marker does: starting the sentence (the footnote
    itself), glued after a word or punctuation ("devices;16", "users).17"), after a word and
    before punctuation or a new sentence ("medical device 24, or", "the MDR 34 The table"), or
    in a list of markers ("17, 18"). Never before a lowercase word ("15 days") and never after
    a quantity or reference word ("is 30", "Article 10")."""
    escaped = re.escape(number)
    if re.match(rf"{escaped}(?!\d)(?![.,]\d)(?!\s+[a-z])", text):
        return True
    glued = rf"(?:(?<=[A-Za-z;:)\]’”\"])|(?<=[A-Za-z)]\.)){escaped}(?!\d)(?![.,]\d)(?!\s+[a-z])"
    if re.search(glued, text):
        return True
    if re.search(rf"(?<=\d,\s){escaped}(?!\d)(?!\s+[a-z])", text):
        return True
    spaced = rf"([A-Za-z)\]]+)\s{escaped}(?=[,;:)]|\.(?:\s|$)|$|\s+[A-Z“\"(])"
    return any(
        match.group(1).casefold() not in _NOT_BEFORE_MARKER for match in re.finditer(spaced, text)
    )


def _footnotes_only(
    old: Sentence, new: Sentence, old_notes: frozenset[str], new_notes: frozenset[str]
) -> bool:
    """The wordings differ only in footnote numbers: each differing number stands where a
    footnote marker does, and either a footnote of that number is printed in its edition or
    the numbers were swapped one for one (renumbering)."""
    old_words, new_words = Counter(old.words), Counter(new.words)
    gone, came = old_words - new_words, new_words - old_words
    if not gone and not came:
        return False
    swapped = sum(gone.values()) == sum(came.values())
    return all(
        word.isdigit()
        and int(word) <= MAX_FOOTNOTE
        and (swapped or word in notes)
        and _marker_at(text, word)
        for differ, notes, text in ((gone, old_notes, old.text), (came, new_notes, new.text))
        for word in differ
    )


def _cover_words(units: Sequence[Sentence]) -> frozenset[str]:
    """Words of the title page, where the document's name and edition label are printed."""
    first = min((unit.page for unit in units if unit.page is not None), default=None)
    return frozenset(word for unit in units if unit.page == first for word in unit.words)


def _cover_label(unit: Sentence, other_cover: frozenset[str]) -> bool:
    """A short added or removed line on a cover page that only names the document or edition:
    it must carry an edition word or a year, and its other words must be on the other
    edition's title page."""
    if not _on_cover(unit) or len(unit.words) > COVER_MAX_WORDS:
        return False
    return _names_an_edition(unit.words) and all(
        word.isdigit() or word in LABEL_WORDS or word in other_cover for word in unit.words
    )


def _pages(units: Sequence[Sentence]) -> tuple[int, ...]:
    ends = {page for unit in units for page in (unit.page, unit.last_page)}
    return tuple(sorted(page for page in ends if page is not None))


def _abbreviated(words: Sequence[str], terms: Mapping[str, str]) -> str:
    """The words with each defined term written as its abbreviation, without spaces (figures
    keep their borders, as in :func:`squashed`)."""
    text = " ".join(["", *(f"|{word}|" if is_number(word) else word for word in words), ""])
    for term, short in terms.items():
        text = text.replace(f" {term} ", f" {short} ").replace(f" {term}s ", f" {short}s ")
    # "medical device software (MDSW)" says the same as "MDSW".
    text = re.sub(r" (\w+)( \1)+(?= )", r" \1", text)
    return text.replace(" ", "")


def _defined_terms(*editions: Sequence[Sentence]) -> dict[str, str]:
    """Terms either edition defines an abbreviation for, longest first."""
    found = abbreviations("\n".join(unit.text for units in editions for unit in units))
    terms = {" ".join(tokens(term)): short.casefold() for short, term in found.items()}
    return dict(sorted(terms.items(), key=lambda item: -len(item[0])))


def _grouped(kind: ChangeKind, units: Sequence[Sentence]) -> list[Change]:
    """Consecutive added (or removed) sentences as changes of at most MAX_GROUP_CHARS."""
    changes: list[Change] = []
    group: list[Sentence] = []

    def flush() -> None:
        if not group:
            return
        text = " ".join(unit.text for unit in group)
        pages = _pages(group)
        if kind == "added":
            change = Change(kind, "", text, (), pages, 0.0, signals("", text))
        else:
            change = Change(kind, text, "", pages, (), 0.0, signals(text, ""))
        changes.append(change)
        group.clear()

    for unit in units:
        if group and sum(len(item.text) for item in group) + len(unit.text) > MAX_GROUP_CHARS:
            flush()
        group.append(unit)
    flush()
    return changes


def _candidates(old_count: int, new_count: int) -> list[tuple[int, int]]:
    """Index pairs to score: all of them in a small block; in a large one, each old sentence
    with the new sentences at about the same relative position (cost grows linearly)."""
    if old_count * new_count <= FULL_PAIRING_LIMIT:
        return [(i, j) for i in range(old_count) for j in range(new_count)]
    pairs: list[tuple[int, int]] = []
    for i in range(old_count):
        centre = round(i * new_count / old_count)
        low, high = max(0, centre - PAIR_WINDOW), min(new_count, centre + PAIR_WINDOW + 1)
        pairs.extend((i, j) for j in range(low, high))
    return pairs


def _pair(
    old: Sequence[Sentence], new: Sequence[Sentence], deadline: float
) -> tuple[list[tuple[Sentence, Sentence, float]], list[Sentence], list[Sentence], bool]:
    """Pairs the most alike sentences of a replaced block; returns pairs, the rest, and whether
    the time budget ran out."""
    found: list[tuple[float, int, int]] = []
    out_of_time = False
    for count, (i, j) in enumerate(_candidates(len(old), len(new))):
        if count % 512 == 0 and time.monotonic() > deadline:
            out_of_time = True
            break
        matcher = SequenceMatcher(None, old[i].words, new[j].words, autojunk=False)
        if matcher.real_quick_ratio() < PAIR_SIMILARITY or matcher.quick_ratio() < PAIR_SIMILARITY:
            continue
        found.append((matcher.ratio(), i, j))
    scored = sorted(found, key=lambda item: (-item[0], item[1], item[2]))
    used_old: set[int] = set()
    used_new: set[int] = set()
    pairs: list[tuple[int, int, float]] = []
    for score, i, j in scored:
        if score < PAIR_SIMILARITY:
            break
        if i in used_old or j in used_new:
            continue
        used_old.add(i)
        used_new.add(j)
        pairs.append((i, j, score))
    pairs.sort(key=lambda item: item[1])
    removed = [unit for i, unit in enumerate(old) if i not in used_old]
    added = [unit for j, unit in enumerate(new) if j not in used_new]
    return [(old[i], new[j], score) for i, j, score in pairs], removed, added, out_of_time


def _pair_elsewhere(
    removed: Sequence[Sequence[Sentence]], added: Sequence[Sequence[Sentence]], deadline: float
) -> tuple[list[tuple[Sentence, Sentence, float]], bool]:
    """Pairs removed and added sentences of different places that are clearly the same passage.
    Only sentences that share a few uncommon words are compared in full."""
    old = [unit for block in removed for unit in block if len(unit.words) >= MOVED_MIN_WORDS]
    new = [unit for block in added for unit in block if len(unit.words) >= MOVED_MIN_WORDS]
    where: dict[str, list[int]] = {}
    for j, unit in enumerate(new):
        for word in set(unit.words):
            where.setdefault(word, []).append(j)
    limit = max(UNCOMMON_IN, len(new) // 100)
    found: list[tuple[float, int, int]] = []
    for i, a in enumerate(old):
        if time.monotonic() > deadline:
            return [], True
        shared = Counter(
            j for word in set(a.words) if len(hits := where.get(word, [])) <= limit for j in hits
        )
        for j, count in shared.items():
            if count < UNCOMMON_SHARED:
                continue
            matcher = SequenceMatcher(None, a.words, new[j].words, autojunk=False)
            if matcher.quick_ratio() >= MOVED_SIMILARITY:
                ratio = matcher.ratio()
                if ratio >= MOVED_SIMILARITY:
                    found.append((ratio, i, j))
    pairs: list[tuple[Sentence, Sentence, float]] = []
    used_old: set[int] = set()
    used_new: set[int] = set()
    for score, i, j in sorted(found, key=lambda item: (-item[0], item[1], item[2])):
        if i not in used_old and j not in used_new:
            used_old.add(i)
            used_new.add(j)
            pairs.append((old[i], new[j], score))
    return pairs, False


def _occurrences(unit: Sentence, units: Sequence[Sentence]) -> int:
    """How often the unit's words stand in the units: whole words for a single short word,
    otherwise the squashed words, so that a different cut or a missing space ("QuestionE")
    does not matter."""
    if len(unit.words) == 1 and len(unit.words[0]) < 4:
        return sum(item.words.count(unit.words[0]) for item in units)
    return "".join(squashed(item.words) for item in units).count(squashed(unit.words))


def _stands_nearby(
    unit: Sentence,
    span: tuple[int, int, int, int],
    old_units: Sequence[Sentence],
    new_units: Sequence[Sentence],
    is_old: bool,
) -> bool:
    """A short added or removed sentence whose words stand at least as often near the
    corresponding place of the other edition as near its own place."""
    if not unit.words or len(unit.words) >= MOVED_MIN_WORDS:
        return False
    if any(character.isdigit() for character in unit.text):
        return False  # a changed number is always reported
    i1, i2, j1, j2 = span
    own, other = (old_units, new_units) if is_old else (new_units, old_units)
    own_low, own_high, other_low, other_high = (i1, i2, j1, j2) if is_old else (j1, j2, i1, i2)
    near_own = own[max(0, own_low - NEARBY_SENTENCES) : own_high + NEARBY_SENTENCES]
    near_other = other[max(0, other_low - NEARBY_SENTENCES) : other_high + NEARBY_SENTENCES]
    return _occurrences(unit, near_other) >= _occurrences(unit, near_own)


def compare(old_pages: Sequence[Page], new_pages: Sequence[Page]) -> Comparison:
    """Compares two editions given as (page number, page text) pairs."""
    old_layout, new_layout = layout_lines(old_pages), layout_lines(new_pages)
    old_units = sentences(old_pages, old_layout)
    new_units = sentences(new_pages, new_layout)
    for units in (old_units, new_units):
        if len(units) > MAX_SENTENCES:
            raise ComparisonTooLarge(len(units))
    deadline = time.monotonic() + PAIRING_SECONDS
    truncated = False
    matcher = SequenceMatcher(
        None,
        [squashed(unit.words) for unit in old_units],
        [squashed(unit.words) for unit in new_units],
        autojunk=False,
    )
    modified: list[tuple[Sentence, Sentence, float]] = []
    removed: list[list[Sentence]] = []
    added: list[list[Sentence]] = []
    unchanged = 0
    spans: dict[int, tuple[int, int, int, int]] = {}  # id(sentence) -> its opcode
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        for unit in (*old_units[i1:i2], *new_units[j1:j2]):
            spans[id(unit)] = (i1, i2, j1, j2)
        if tag == "equal":
            unchanged += i2 - i1
        elif tag == "delete":
            removed.append(old_units[i1:i2])
        elif tag == "insert":
            added.append(new_units[j1:j2])
        else:
            pairs, gone, new, out_of_time = _pair(old_units[i1:i2], new_units[j1:j2], deadline)
            truncated = truncated or out_of_time
            modified.extend(pairs)
            if gone:
                removed.append(gone)
            if new:
                added.append(new)
    # A sentence that was removed in one place and added unchanged in another only moved.
    removed_words = Counter(squashed(unit.words) for block in removed for unit in block)
    added_words = Counter(squashed(unit.words) for block in added for unit in block)
    moved_words = removed_words & added_words
    moved = sum(moved_words.values())

    def without_moved(blocks: list[list[Sentence]]) -> list[list[Sentence]]:
        budget = Counter(moved_words)
        kept_blocks = []
        for block in blocks:
            kept = []
            for unit in block:
                key = squashed(unit.words)
                if budget[key] > 0:
                    budget[key] -= 1
                else:
                    kept.append(unit)
            if kept:
                kept_blocks.append(kept)
        return kept_blocks

    removed, added = without_moved(removed), without_moved(added)
    old_text = "".join(squashed(unit.words) for unit in old_units)
    new_text = "".join(squashed(unit.words) for unit in new_units)

    def still_there(unit: Sentence, own: str, other: str) -> bool:
        """It stands in the other edition as often, inside a longer or between other sentences."""
        key = squashed(unit.words)
        return (
            len(unit.words) >= MOVED_MIN_WORDS
            and key in other
            and own.count(key) <= other.count(key)
        )

    def without_resplit(blocks: list[list[Sentence]], own: str, other: str) -> list[list[Sentence]]:
        nonlocal moved
        kept_blocks = []
        for block in blocks:
            kept = [unit for unit in block if not still_there(unit, own, other)]
            moved += len(block) - len(kept)
            if kept:
                kept_blocks.append(kept)
        return kept_blocks

    removed = without_resplit(removed, old_text, new_text)
    added = without_resplit(added, new_text, old_text)

    def without_nearby(blocks: list[list[Sentence]], is_old: bool) -> list[list[Sentence]]:
        nonlocal moved
        kept_blocks = []
        for block in blocks:
            kept = [
                unit
                for unit in block
                if not _stands_nearby(unit, spans[id(unit)], old_units, new_units, is_old)
            ]
            moved += len(block) - len(kept)
            if kept:
                kept_blocks.append(kept)
        return kept_blocks

    removed = without_nearby(removed, True)
    added = without_nearby(added, False)
    # What is left, wherever it stands: a passage that moved and changed is one change.
    elsewhere, out_of_time = _pair_elsewhere(removed, added, deadline)
    truncated = truncated or out_of_time
    modified.extend(elsewhere)
    taken = {id(unit) for a, b, _ in elsewhere for unit in (a, b)}
    removed = [[unit for unit in block if id(unit) not in taken] for block in removed]
    added = [[unit for unit in block if id(unit) not in taken] for block in added]

    old_cover = _cover_words(old_units)
    new_cover = _cover_words(new_units)
    old_notes, new_notes = _footnote_numbers(old_units), _footnote_numbers(new_units)
    terms = _defined_terms(old_units, new_units)
    labels = 0
    changes: list[Change] = []
    for a, b, score in modified:
        if squashed(a.words) == squashed(b.words):
            continue
        if still_there(a, old_text, new_text) and still_there(b, new_text, old_text):
            moved += 1  # the same words, cut into sentences differently
            continue
        if _label_only(a, b, old_cover, new_cover):
            labels += 1
            continue
        kind: ChangeKind = "modified"
        if _numbering_only(a, b):
            kind = "numbering"
        elif _footnotes_only(a, b, old_notes, new_notes):
            kind = "footnote_number"
        elif _abbreviated(a.words, terms) == _abbreviated(b.words, terms):
            kind = "abbreviation"
        changes.append(
            Change(
                kind,
                a.text,
                b.text,
                _pages([a]),
                _pages([b]),
                round(score, 3),
                signals(a.text, b.text),
            )
        )
    for block in removed:
        kept = [unit for unit in block if not _cover_label(unit, new_cover)]
        labels += len(block) - len(kept)
        changes.extend(_grouped("removed", kept))
    for block in added:
        kept = [unit for unit in block if not _cover_label(unit, old_cover)]
        labels += len(block) - len(kept)
        changes.extend(_grouped("added", kept))
    changes.sort(
        key=lambda change: (
            change.new_page or change.old_page or 0,
            change.old_page or 0,
            change.kind,
        )
    )
    return Comparison(
        changes=tuple(changes),
        old_sentences=len(old_units),
        new_sentences=len(new_units),
        unchanged=unchanged,
        moved=moved,
        edition_labels=labels,
        truncated=truncated,
        old_layout_lines=tuple(sorted(old_layout)),
        new_layout_lines=tuple(sorted(new_layout)),
    )
