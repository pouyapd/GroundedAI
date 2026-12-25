"""Lay out a suite's documents on pages and write them as PDFs, knowing where every fact lands.

The layout is deterministic: fixed-width lines, a running header with the document title and a
footer "Page n of N" on every page. Because DocStress does the layout itself, it knows for each
fact the sentence that states it, the page(s) that sentence is on, the page with the value, and
which words of the sentence are on which page. Those are the ground truth for the extraction,
retrieval and citation checks.

Two layout controls serve the boundary edits:

* ``page_breaks``: start a new page inside a fact's sentence, just before or just after the
  value, so the sentence is split by the footer and the next page's header;
* ``filler``: insert neutral text before a fact's paragraph, which moves the fact to a different
  position relative to every fixed-size chunk boundary (and possibly to another page).
"""

from __future__ import annotations

import hashlib
import itertools
import re
from dataclasses import dataclass, field
from typing import Literal

from docstress.model import PLACEHOLDER, TABLE_LABEL_WIDTH, Block, SourceDocument, Suite
from docstress.pdf import make_pdf

LINE_WIDTH = 90
BODY_LINES = 44

BreakMode = Literal["before_value", "after_value"]

# Neutral sentences for filler text: no figures and none of the words the demo suites ask about.
FILLER_SENTENCES = (
    "Keep this document with the equipment and make it available to every operator.",
    "Read the whole section before you start the work it describes.",
    "The illustrations are for guidance and may differ in detail from your installation.",
    "Contact your service partner if any part of these instructions is unclear.",
    "Local rules and regulations may apply in addition to this document.",
    "Record every inspection in the logbook supplied with the equipment.",
    "Use only parts and accessories approved by the manufacturer.",
    "Report any damage found during unpacking before installation begins.",
)


@dataclass(frozen=True, slots=True)
class Layout:
    page_breaks: dict[str, BreakMode] = field(default_factory=dict)
    filler: dict[str, int] = field(default_factory=dict)
    # The written form of a fact's value, when an edit restates it ("40 degrees Celsius").
    surface: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class FactLocation:
    fact: str
    document: str
    filename: str
    sentence: str
    pages: tuple[int, ...]
    value_page: int
    # The words of the sentence on each page, in reading order: (page, text).
    fragments: tuple[tuple[int, str], ...]


@dataclass(frozen=True, slots=True)
class RenderedDocument:
    id: str
    title: str
    filename: str
    pdf: bytes
    pages: tuple[str, ...]

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.pdf).hexdigest()


@dataclass(frozen=True, slots=True)
class RenderedSuite:
    documents: tuple[RenderedDocument, ...]
    locations: dict[str, FactLocation]

    def document(self, filename: str) -> RenderedDocument:
        for document in self.documents:
            if document.filename == filename:
                return document
        raise KeyError(filename)


# ---------------------------------------------------------------------------- internals
@dataclass(slots=True)
class _Item:
    """One paragraph, heading or table row, with the facts in it and forced breaks."""

    text: str
    kind: str
    facts: dict[str, tuple[int, int]] = field(default_factory=dict)  # fact -> value span
    breaks: list[int] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class _Line:
    text: str
    item: int | None  # None: blank line
    start: int = 0
    end: int = 0


_BREAK = _Line("\f", None)


def _fill(
    block_text: str, suite: Suite, surface: dict[str, str]
) -> tuple[str, dict[str, tuple[int, int]]]:
    out: list[str] = []
    spans: dict[str, tuple[int, int]] = {}
    position = 0
    length = 0
    for match in PLACEHOLDER.finditer(block_text):
        before = block_text[position : match.start()]
        out.append(before)
        length += len(before)
        fact_id = match.group(1)
        value_text = surface.get(fact_id) or suite.facts[fact_id].value.text
        spans[match.group(1)] = (length, length + len(value_text))
        out.append(value_text)
        length += len(value_text)
        position = match.end()
    out.append(block_text[position:])
    return "".join(out), spans


def _filler(characters: int, pool: tuple[str, ...] = FILLER_SENTENCES) -> str:
    sentences: list[str] = []
    index = 0
    while sum(len(s) + 1 for s in sentences) < characters:
        sentences.append(pool[index % len(pool)])
        index += 1
    return " ".join(sentences)


def sentence_span(text: str, start: int, end: int) -> tuple[int, int]:
    """The sentence of ``text`` that contains [start, end)."""
    begin = 0
    for match in re.finditer(r"[.!?](?=\s+[A-Z(])", text[:start]):
        begin = match.end()
    while begin < len(text) and text[begin].isspace():
        begin += 1
    stop = re.search(r"[.!?](?=\s|$)", text[end:])
    finish = end + stop.end() if stop else len(text)
    return begin, finish


def _items(document: SourceDocument, suite: Suite, layout: Layout) -> list[_Item]:
    items: list[_Item] = []
    for block in document.blocks:
        rows = _block_texts(block)
        for kind, raw in rows:
            text, spans = _fill(raw, suite, layout.surface)
            for fact_id in spans:
                if fact_id in layout.filler:
                    filler = _filler(layout.filler[fact_id], suite.filler or FILLER_SENTENCES)
                    items.append(_Item(filler, "paragraph"))
            item = _Item(text, kind, spans)
            for fact_id, (start, end) in spans.items():
                mode = layout.page_breaks.get(fact_id)
                if mode == "before_value":
                    item.breaks.append(start)
                elif mode == "after_value":
                    after = re.search(r"\s", text[end:])
                    if after:  # a value at the very end of a paragraph cannot be split after
                        item.breaks.append(end + after.start())
            items.append(item)
    return items


def _block_texts(block: Block) -> list[tuple[str, str]]:
    if block.kind == "table":
        return [("row", f"{label:<{TABLE_LABEL_WIDTH}}{value}") for label, value in block.rows]
    return [(block.kind, block.text)]


def _wrap(text: str, item: int, start: int, stop: int) -> list[_Line]:
    lines: list[_Line] = []
    words = [(m.start() + start, m.end() + start) for m in re.finditer(r"\S+", text[start:stop])]
    line_start = line_end = -1
    for word_start, word_end in words:
        if line_start < 0:
            line_start, line_end = word_start, word_end
        elif word_end - line_start <= LINE_WIDTH:
            line_end = word_end
        else:
            lines.append(_Line(text[line_start:line_end], item, line_start, line_end))
            line_start, line_end = word_start, word_end
    if line_start >= 0:
        lines.append(_Line(text[line_start:line_end], item, line_start, line_end))
    return lines


def _lines(items: list[_Item]) -> list[_Line]:
    lines: list[_Line] = []
    previous_kind = ""
    for index, item in enumerate(items):
        if item.kind != "row" or previous_kind != "row":
            lines.append(_Line("", None))
        if item.kind == "row":  # table rows keep their padding: one line each, never wrapped
            lines.append(_Line(item.text, index, 0, len(item.text)))
        else:
            cuts = [0, *sorted(item.breaks), len(item.text)]
            for part, (start, stop) in enumerate(itertools.pairwise(cuts)):
                if part:
                    lines.append(_BREAK)
                lines.extend(_wrap(item.text, index, start, stop))
        previous_kind = item.kind
    return lines


def _paginate(lines: list[_Line]) -> list[list[_Line]]:
    pages: list[list[_Line]] = [[]]
    for line in lines:
        if line is _BREAK:
            pages.append([])
            continue
        if len(pages[-1]) >= BODY_LINES:
            pages.append([])
        if line.item is None and not pages[-1]:
            continue  # no blank line at the top of a page
        pages[-1].append(line)
    return [page for page in pages if page]


def render_document(
    document: SourceDocument, suite: Suite, layout: Layout | None = None
) -> tuple[RenderedDocument, dict[str, FactLocation]]:
    layout = layout or Layout()
    items = _items(document, suite, layout)
    pages = _paginate(_lines(items))
    total = len(pages)
    texts = [
        "\n".join([document.title, "", *(line.text for line in page), "", f"Page {n} of {total}"])
        for n, page in enumerate(pages, start=1)
    ]
    pdf = make_pdf(texts, title=document.title, wrap_width=LINE_WIDTH + 10)
    rendered = RenderedDocument(document.id, document.title, document.filename, pdf, tuple(texts))

    locations: dict[str, FactLocation] = {}
    for index, item in enumerate(items):
        for fact_id, (value_start, value_end) in item.facts.items():
            begin, finish = (
                (0, len(item.text))
                if item.kind == "row"
                else sentence_span(item.text, value_start, value_end)
            )
            fragments: list[tuple[int, str]] = []
            value_page = 0
            for page_number, page in enumerate(pages, start=1):
                parts = [
                    item.text[max(begin, line.start) : min(finish, line.end)]
                    for line in page
                    if line.item == index and line.start < finish and line.end > begin
                ]
                if parts:
                    fragments.append((page_number, " ".join(p.strip() for p in parts)))
                if any(
                    line.item == index and line.start <= value_start < line.end for line in page
                ):
                    value_page = page_number
            sentence = " ".join(item.text[begin:finish].split())
            locations[fact_id] = FactLocation(
                fact=fact_id,
                document=document.id,
                filename=document.filename,
                sentence=sentence,
                pages=tuple(page for page, _ in fragments),
                value_page=value_page,
                fragments=tuple(fragments),
            )
    return rendered, locations


def render_suite(suite: Suite, layout: Layout | None = None) -> RenderedSuite:
    documents: list[RenderedDocument] = []
    locations: dict[str, FactLocation] = {}
    for document in suite.documents:
        rendered, found = render_document(document, suite, layout)
        documents.append(rendered)
        locations.update(found)
    return RenderedSuite(tuple(documents), locations)
