"""Deterministic chunking with source-location tracking.

Pages are joined into one text so that chunks may cross page boundaries; each
chunk keeps its character span in that text, the first/last page it covers and,
when it covers several pages, where each later page starts inside the chunk.
Splitting uses LangChain's ``RecursiveCharacterTextSplitter``: paragraph, then line, then
sentence, then word boundaries; with ``boundaries="sentence"``, sentence ends come before line
breaks, so a chunk does not stop in the middle of a sentence that a PDF wrapped over lines.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from langchain_text_splitters import RecursiveCharacterTextSplitter

if TYPE_CHECKING:
    from groundedai.core.config import Settings

from groundedai.ingestion.parsers import PageText, PdfEngine
from groundedai.ingestion.pdf_cleanup import TextCleanup

ChunkBoundaries = Literal["line", "sentence"]

PAGE_SEPARATOR = "\n\n"
# Between two pages when a sentence runs on from one to the next (text clean-up v2): a single
# line break, so the sentence is not split at the page break (QA-005).
CONTINUATION_SEPARATOR = "\n"
CHUNKER_VERSION = 1
# Revision of the v2 clean-up recorded with each index, so indexes built by an earlier v2 are
# reported as outdated: 2 = content lines that differ only in numbers are kept (QA-006) and
# sentences that run across a page break are kept whole (QA-005).
TEXT_CLEANUP_V2_REVISION = 2
_RUN_ON_WORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "as",
        "at",
        "by",
        "for",
        "from",
        "in",
        "into",
        "of",
        "on",
        "or",
        "per",
        "than",
        "that",
        "the",
        "to",
        "with",
        "which",
        "who",
        "whose",
        "shall",
        "should",
        "must",
        "may",
        "can",
        "be",
        "is",
        "are",
    ]
)


@dataclass(frozen=True, slots=True)
class ChunkingConfig:
    chunk_size: int
    chunk_overlap: int
    # How PDF text is prepared before chunking ("v1": as extracted; "v2": see pdf_cleanup).
    text_cleanup: TextCleanup = "v1"
    # Which PDF engine extracted the text (see parsers.PdfEngine).
    pdf_engine: PdfEngine = "pypdf"
    # Where a chunk may end inside a paragraph ("line": any line break; "sentence": a sentence
    # end first).
    boundaries: ChunkBoundaries = "line"

    @classmethod
    def from_settings(cls, settings: Settings) -> ChunkingConfig:
        return cls(
            settings.chunk_size,
            settings.chunk_overlap,
            settings.text_cleanup,
            settings.pdf_engine,
            settings.chunk_boundaries,
        )

    def as_dict(self) -> dict[str, object]:
        record: dict[str, object] = {
            "chunk_size": self.chunk_size,
            "chunk_overlap": self.chunk_overlap,
            "splitter": "langchain_text_splitters.RecursiveCharacterTextSplitter",
            "version": CHUNKER_VERSION,
        }
        if self.text_cleanup != "v1":  # v1 records stay byte-identical to earlier reports
            record["text_cleanup"] = self.text_cleanup
            record["text_cleanup_revision"] = TEXT_CLEANUP_V2_REVISION
        if self.pdf_engine != "pypdf":  # pypdf records stay identical to earlier ones
            record["pdf_engine"] = self.pdf_engine
        if self.boundaries != "line":  # line records stay identical to earlier ones
            record["boundaries"] = self.boundaries
        return record


@dataclass(frozen=True, slots=True)
class ChunkSpec:
    index: int
    text: str
    char_start: int
    char_end: int
    page_start: int | None
    page_end: int | None
    # (offset in ``text``, page number) for each page that starts inside the chunk.
    page_breaks: tuple[tuple[int, int], ...] = ()

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class PageSpan:
    start: int
    end: int
    number: int | None


def runs_on(previous: str, following: str) -> bool:
    """The sentence at the end of ``previous`` page continues at the start of ``following``:
    the page ends without sentence punctuation and the next starts in lower case, or the page
    ends with a comma or a word that cannot end a sentence ("the", "shall", "of")."""
    end = previous.rstrip()
    start = following.lstrip()
    if not end or not start or end[-1] in '.!?:;)]"”':
        return False
    if start[0].islower() or (start[0].isdigit() and end[-1].islower()):
        return True
    last_word = end.split()[-1].casefold()
    return end[-1] in ",–-(" or last_word in _RUN_ON_WORDS


def join_pages(
    pages: Sequence[PageText], cleanup: TextCleanup = "v1"
) -> tuple[str, list[PageSpan]]:
    """Joins the pages with a blank line between them; with text clean-up v2, a single line
    break where a sentence runs on to the next page. Every caller that maps chunk offsets
    back to the text must join with the same clean-up."""
    parts: list[str] = []
    spans: list[PageSpan] = []
    cursor = 0
    for page in pages:
        if not page.text:
            continue
        if parts:
            run_on = cleanup == "v2" and runs_on(parts[-1], page.text)
            separator = CONTINUATION_SEPARATOR if run_on else PAGE_SEPARATOR
            parts.append(separator)
            cursor += len(separator)
        spans.append(PageSpan(cursor, cursor + len(page.text), page.number))
        parts.append(page.text)
        cursor += len(page.text)
    return "".join(parts), spans


def chunk_id_for(document_id: str, index: int) -> str:
    return f"{document_id}:{index:04d}"


_LINE_SEPARATORS = ["\n\n", "\n", ". ", "? ", "! ", "; ", ", ", " ", ""]
# Regular expressions: a line that ends a sentence, a sentence end inside a line (before a
# capital, a digit or a bullet), a clause end, then any line break, comma or space.
_SENTENCE_SEPARATORS = [
    r"\n\n",
    r"(?<=[.!?;:])\n",
    r"(?<=[.!?])[ \n](?=[\"'“(\[]?[A-Z0-9•])",
    r"(?<=[;:])[ \n]",
    r"\n",
    r"(?<=,) ",
    r" ",
    "",
]


def _make_splitter(config: ChunkingConfig) -> RecursiveCharacterTextSplitter:
    sentence = config.boundaries == "sentence"
    return RecursiveCharacterTextSplitter(
        chunk_size=config.chunk_size,
        chunk_overlap=config.chunk_overlap,
        separators=_SENTENCE_SEPARATORS if sentence else _LINE_SEPARATORS,
        is_separator_regex=sentence,
        keep_separator="end",
        strip_whitespace=True,
        add_start_index=True,
    )


def chunk_pages(pages: Sequence[PageText], config: ChunkingConfig) -> list[ChunkSpec]:
    full_text, spans = join_pages(pages, config.text_cleanup)
    if not full_text.strip():
        return []
    places: list[tuple[int, int]] = []
    search_from = 0
    for document in _make_splitter(config).create_documents([full_text]):
        text = document.page_content
        start = int(document.metadata.get("start_index", -1))
        if start < 0 or full_text[start : start + len(text)] != text:
            # Recover the offset ourselves if the splitter's estimate is off.
            start = full_text.find(text, search_from)
            if start < 0:
                start = full_text.find(text)
            if start < 0:  # pragma: no cover - would indicate a splitter bug
                raise RuntimeError("chunk text not found in source text")
        places.append((start, start + len(text)))
        search_from = start + 1
    if config.boundaries == "sentence":
        # The splitter drops the white space it cuts at. The chunk before the cut keeps it, so
        # that neighbouring chunks join into exactly the text of the document.
        for index in range(len(places) - 1):
            start, end = places[index]
            following = places[index + 1][0]
            if end < following and not full_text[end:following].strip():
                places[index] = (start, following)

    chunks: list[ChunkSpec] = []
    for start, end in places:
        covered = [span.number for span in spans if span.start < end and span.end > start]
        numbered = [number for number in covered if number is not None]
        breaks = tuple(
            (span.start - start, span.number)
            for span in spans
            if span.number is not None and start < span.start < end
        )
        chunks.append(
            ChunkSpec(
                index=len(chunks),
                text=full_text[start:end],
                char_start=start,
                char_end=end,
                page_start=min(numbered) if numbered else None,
                page_end=max(numbered) if numbered else None,
                page_breaks=breaks,
            )
        )
    return chunks


def page_at(
    offset: int,
    page_start: int | None,
    page_end: int | None,
    page_breaks: Sequence[Sequence[int]] | None,
) -> int | None:
    """The page on which the character at ``offset`` of a chunk's text lies.

    ``None`` when it cannot be told: no page numbers, or a multi-page chunk indexed
    before page breaks were recorded.
    """
    if page_start is None:
        return None
    if page_end is None or page_end == page_start:
        return page_start
    if not page_breaks:
        return None
    page = page_start
    for break_offset, number in page_breaks:
        if offset < break_offset:
            break
        page = number
    return page
