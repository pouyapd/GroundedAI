"""Compare two editions of a document: which passages were added, removed or changed, and where.

The comparison works on sentences, not on retrieved passages, so it does not depend on what a
question happens to retrieve. Steps:

1. **Layout lines are left out.** A short line that recurs on at least
   :data:`BOILERPLATE_SHARE` of a document's pages (at least three), with its digits ignored, is a
   running header or footer ("MDCG 2019-9 Rev.1", "Page 3 of 24", "4(24)"). Table-of-contents
   lines (dot leaders) are left out too. Each edition is cleaned with its own pages, so a header
   that names the revision does not show up as a change.
2. **Sentences across pages.** Each page is split into sentences; a sentence cut by a page break
   is joined again, so repagination alone produces no change. A sentence keeps the page it
   starts on.
3. **Alignment.** The two sentence sequences are aligned with :class:`difflib.SequenceMatcher`
   on their words (case, punctuation, quote and dash forms ignored). Inside a replaced block,
   sentences are paired when their words are at least :data:`PAIR_SIMILARITY` alike
   ("modified"); the rest are "added" or "removed". A sentence that only moved is counted, not
   reported. Consecutive added (or removed) sentences form one change.
4. **Signals.** Each change lists what a reviewer should look at first: figures that differ,
   obligation words that differ ("should" / "shall"), a negation added or removed, device
   classes, and references to articles, annexes, rules or sections.

Limits: the comparison is textual. It reports what changed in the wording and points at
changes that often matter; it does not decide whether a change matters for a given device, and
a change in meaning expressed with the same words (a changed table layout, a figure) is not
seen. Tables are compared as the text the PDF extraction gives.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Literal

from groundedai.core.quantities import MONTHS
from groundedai.core.text import WORD_RE, extract_numbers, normalize_whitespace, split_sentences

ChangeKind = Literal["added", "removed", "modified"]

BOILERPLATE_SHARE = 0.3
BOILERPLATE_MIN_PAGES = 3
BOILERPLATE_MAX_CHARS = 120
PAIR_SIMILARITY = 0.5
MAX_GROUP_CHARS = 1500

_LEADER_RE = re.compile(r"(?:\.\s?){4,}|…{2,}|_{4,}")
_DIGITS_RE = re.compile(r"\d+")
# A table-of-contents line once its dot leaders are lost: a title that ends in a page number.
_TOC_LINE_RE = re.compile(r"\S.*\s\d{1,3}$")
TOC_MIN_LINES = 5
TOC_SHARE = 0.5
# Footnote markers glued to a word ("regulations1", "process.26", "process .31"): they are
# renumbered whenever a footnote is added, so they are left out of the comparison.
_FOOTNOTE_RE = re.compile(
    r"(?<=[A-Za-z]{3})\d{1,2}(?=[\s,;:)]|$)|(?<=[A-Za-z)])\s?\.\d{1,3}(?=\s|$)"
)
_SENTENCE_END = (".", "!", "?", ":", ";", '"', "”", ")")
_OBLIGATION = (
    "shall",
    "must",
    "should",
    "may",
    "can",
    "required",
    "mandatory",
    "recommended",
    "optional",
    "need",
)
_NEGATION = ("not", "no", "never", "none", "without", "neither", "nor")
# Words of an edition label ("Rev.1", "June 2025", "revision 1 changes"): a change made only of
# these, digits and words of the other edition's cover pages is the edition's label, not content.
LABEL_WORDS = frozenset(
    {month.casefold() for month in MONTHS}
    | {"rev", "revision", "version", "edition", "draft", "final", "update", "updated", "changes"}
)
COVER_PAGES = 2
COVER_MAX_WORDS = 20
_CLASS_RE = re.compile(r"\bclass(?:es)?\s+(I{1,3}[ab]?|[A-D])\b", re.IGNORECASE)
_REFERENCE_RE = re.compile(
    r"\b(article|annex|rule|section|chapter|appendix)\s+([0-9IVXL]+(?:\.[0-9]+)*[a-z]?)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class Sentence:
    page: int | None
    text: str
    words: tuple[str, ...]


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
    old_layout_lines: tuple[str, ...] = field(default_factory=tuple)
    new_layout_lines: tuple[str, ...] = field(default_factory=tuple)

    def counts(self) -> dict[str, int]:
        counter = Counter(change.kind for change in self.changes)
        return {kind: counter.get(kind, 0) for kind in ("added", "removed", "modified")}


Page = tuple[int | None, str]


def _canonical(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[‘’´`]", "'", text)
    text = re.sub(r"[“”]", '"', text)
    return re.sub(r"[‐-―]", "-", text)


def _without_footnotes(text: str) -> str:
    return _FOOTNOTE_RE.sub(lambda match: "." if "." in match.group(0) else "", text)


def _words(text: str) -> tuple[str, ...]:
    return tuple(word.casefold() for word in WORD_RE.findall(_canonical(_without_footnotes(text))))


def _squashed(words: Sequence[str]) -> str:
    """The words without the spaces between them: "se rvice" and "service" are one word that
    the PDF extraction split in one edition only."""
    return "".join(words)


def _line_key(line: str) -> str:
    return _DIGITS_RE.sub("#", " ".join(_words(line)))


def layout_lines(pages: Sequence[Page]) -> set[str]:
    """Keys of short lines that recur on many pages: running headers, footers, page numbers."""
    with_text = [text for _, text in pages if text.strip()]
    if len(with_text) < BOILERPLATE_MIN_PAGES:
        return set()
    seen: Counter[str] = Counter()
    for text in with_text:
        keys = {
            _line_key(line)
            for line in text.splitlines()
            if line.strip() and len(line.strip()) <= BOILERPLATE_MAX_CHARS
        }
        seen.update(key for key in keys if key)
    needed = max(BOILERPLATE_MIN_PAGES, round(BOILERPLATE_SHARE * len(with_text)))
    return {key for key, count in seen.items() if count >= needed}


def _is_contents_page(lines: Sequence[str]) -> bool:
    listed = sum(1 for line in lines if _TOC_LINE_RE.match(line))
    return listed >= TOC_MIN_LINES and listed >= TOC_SHARE * len(lines)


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
        if not any(character.isalpha() for character in stripped):
            continue  # page numbers, bare figures of a layout table
        kept.append(stripped)
    return "\n".join(kept)


def sentences(pages: Sequence[Page], layout: set[str] | None = None) -> list[Sentence]:
    """The document's sentences in reading order, each with the page it starts on."""
    layout = layout_lines(pages) if layout is None else layout
    units: list[tuple[int | None, str]] = []
    for number, text in pages:
        parts = split_sentences(_clean_page(text, layout))
        if units and parts and not units[-1][1].endswith(_SENTENCE_END) and parts[0][:1].islower():
            page, previous = units[-1]
            units[-1] = (page, f"{previous} {parts[0]}")
            parts = parts[1:]
        units.extend((number, part) for part in parts)
    result = []
    for page, text in units:
        words = _words(text)
        if words:
            result.append(Sentence(page, normalize_whitespace(text), words))
    return result


def _similarity(a: Sentence, b: Sentence) -> float:
    return SequenceMatcher(None, a.words, b.words, autojunk=False).ratio()


def _numbers(text: str) -> set[str]:
    return set(extract_numbers(text))


def _terms(words: Sequence[str], vocabulary: Sequence[str]) -> list[str]:
    return [word for word in vocabulary if word in words]


def signals(old: str, new: str) -> tuple[str, ...]:
    """What differs between two wordings that a reviewer should check first."""
    found: list[str] = []
    old_numbers = _numbers(_without_footnotes(old))
    new_numbers = _numbers(_without_footnotes(new))
    if old_numbers != new_numbers and (old_numbers or new_numbers):
        gone = ", ".join(sorted(old_numbers - new_numbers)) or "none"
        added = ", ".join(sorted(new_numbers - old_numbers)) or "none"
        found.append(f"figures: {gone} -> {added}")
    old_words, new_words = _words(old), _words(new)
    old_obligation = _terms(old_words, _OBLIGATION)
    new_obligation = _terms(new_words, _OBLIGATION)
    if old_obligation != new_obligation:
        found.append(
            "obligation wording: "
            f"{'/'.join(old_obligation) or 'none'} -> {'/'.join(new_obligation) or 'none'}"
        )
    old_negations = sum(old_words.count(word) for word in _NEGATION)
    new_negations = sum(new_words.count(word) for word in _NEGATION)
    if old_negations != new_negations:
        found.append("negation added" if new_negations > old_negations else "negation removed")
    old_classes = {match.upper() for match in _CLASS_RE.findall(old)}
    new_classes = {match.upper() for match in _CLASS_RE.findall(new)}
    if old_classes != new_classes:
        found.append(
            f"classes: {', '.join(sorted(old_classes)) or 'none'} -> "
            f"{', '.join(sorted(new_classes)) or 'none'}"
        )
    old_refs = {" ".join(match).casefold() for match in _REFERENCE_RE.findall(old)}
    new_refs = {" ".join(match).casefold() for match in _REFERENCE_RE.findall(new)}
    if old_refs != new_refs:
        found.append("references changed")
    return tuple(found)


def _label_only(words: Counter[str]) -> bool:
    return bool(words) and all(word.isdigit() or word in LABEL_WORDS for word in words)


def _cover_words(units: Sequence[Sentence]) -> frozenset[str]:
    return frozenset(
        word
        for unit in units
        if unit.page is not None and unit.page <= COVER_PAGES
        for word in unit.words
    )


def _cover_label(unit: Sentence, other_cover: frozenset[str]) -> bool:
    """A short added or removed line on a cover page that only names the document or edition."""
    if unit.page is None or unit.page > COVER_PAGES or len(unit.words) > COVER_MAX_WORDS:
        return False
    return all(word.isdigit() or word in LABEL_WORDS or word in other_cover for word in unit.words)


def _pages(units: Sequence[Sentence]) -> tuple[int, ...]:
    return tuple(sorted({unit.page for unit in units if unit.page is not None}))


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


def _pair(
    old: Sequence[Sentence], new: Sequence[Sentence]
) -> tuple[list[tuple[Sentence, Sentence, float]], list[Sentence], list[Sentence]]:
    """Pairs the most alike sentences of a replaced block; returns pairs and the rest."""
    scored = sorted(
        ((_similarity(a, b), i, j) for i, a in enumerate(old) for j, b in enumerate(new)),
        key=lambda item: (-item[0], item[1], item[2]),
    )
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
    return [(old[i], new[j], score) for i, j, score in pairs], removed, added


def compare(old_pages: Sequence[Page], new_pages: Sequence[Page]) -> Comparison:
    """Compares two editions given as (page number, page text) pairs."""
    old_layout, new_layout = layout_lines(old_pages), layout_lines(new_pages)
    old_units = sentences(old_pages, old_layout)
    new_units = sentences(new_pages, new_layout)
    matcher = SequenceMatcher(
        None,
        [_squashed(unit.words) for unit in old_units],
        [_squashed(unit.words) for unit in new_units],
        autojunk=False,
    )
    modified: list[tuple[Sentence, Sentence, float]] = []
    removed: list[list[Sentence]] = []
    added: list[list[Sentence]] = []
    unchanged = 0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            unchanged += i2 - i1
        elif tag == "delete":
            removed.append(old_units[i1:i2])
        elif tag == "insert":
            added.append(new_units[j1:j2])
        else:
            pairs, gone, new = _pair(old_units[i1:i2], new_units[j1:j2])
            modified.extend(pairs)
            if gone:
                removed.append(gone)
            if new:
                added.append(new)
    # A sentence that was removed in one place and added unchanged in another only moved.
    removed_words = Counter(_squashed(unit.words) for block in removed for unit in block)
    added_words = Counter(_squashed(unit.words) for block in added for unit in block)
    moved_words = removed_words & added_words
    moved = sum(moved_words.values())

    def without_moved(blocks: list[list[Sentence]]) -> list[list[Sentence]]:
        budget = Counter(moved_words)
        kept_blocks = []
        for block in blocks:
            kept = []
            for unit in block:
                key = _squashed(unit.words)
                if budget[key] > 0:
                    budget[key] -= 1
                else:
                    kept.append(unit)
            if kept:
                kept_blocks.append(kept)
        return kept_blocks

    old_cover = _cover_words(old_units)
    new_cover = _cover_words(new_units)
    labels = 0
    changes: list[Change] = []
    for a, b, score in modified:
        if _squashed(a.words) == _squashed(b.words):
            continue
        if _label_only(
            (Counter(a.words) - Counter(b.words)) + (Counter(b.words) - Counter(a.words))
        ):
            labels += 1
            continue
        changes.append(
            Change(
                "modified",
                a.text,
                b.text,
                _pages([a]),
                _pages([b]),
                round(score, 3),
                signals(a.text, b.text),
            )
        )
    for block in without_moved(removed):
        kept = [unit for unit in block if not _cover_label(unit, new_cover)]
        labels += len(block) - len(kept)
        changes.extend(_grouped("removed", kept))
    for block in without_moved(added):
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
        old_layout_lines=tuple(sorted(old_layout)),
        new_layout_lines=tuple(sorted(new_layout)),
    )
