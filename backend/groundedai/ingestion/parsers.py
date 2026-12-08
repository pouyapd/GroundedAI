"""Text extraction from PDF and plain-text files.

Document content is treated as data only: nothing in a file is executed,
followed as an instruction or used to build a path. PDF parsing is bounded by
a page limit, a total character limit and a time limit.

Two PDF engines are available (``PdfEngine``): PDFium (default; faster, fewer spurious spaces
inside words, footnote markers kept apart from numbers, see ``pdfium_text``) and the pure-Python
pypdf (used where PDFium cannot run, such as the in-browser demo).

Pages without a text layer (scanned images, figures) are listed in
``ParsedDocument.pages_without_text`` so the application can say which pages were not searched
instead of implying the whole file was.
"""

from __future__ import annotations

import io
import logging
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from time import monotonic
from typing import Any, Literal

from groundedai.core.errors import DocumentParseError, EmptyDocument, GroundedAIError
from groundedai.core.text import clean_extracted_text
from groundedai.ingestion.pdf_cleanup import TextCleanup, clean_pdf_pages

logger = logging.getLogger(__name__)

MAX_TITLE_CHARS = 300
# A page whose extracted text has fewer letters or digits than this has no usable text layer.
MIN_PAGE_TEXT_CHARS = 1

PdfEngine = Literal["pdfium", "pypdf"]
# PDFium is not thread-safe; documents are parsed in worker threads.
_PDFIUM_LOCK = threading.Lock()


@dataclass(frozen=True, slots=True)
class PageText:
    number: int | None
    text: str


@dataclass(frozen=True, slots=True)
class ParsedDocument:
    pages: list[PageText]
    title: str | None
    page_count: int | None
    metadata: dict[str, Any] = field(default_factory=dict)
    # PDF pages (1-based) without extractable text: not searchable without OCR.
    pages_without_text: list[int] = field(default_factory=list)
    # Footnote reference digits written as superscripts (PDFium engine only).
    footnote_markers: int = 0

    @property
    def char_count(self) -> int:
        return sum(len(page.text) for page in self.pages)


def parse_document(
    data: bytes,
    extension: str,
    *,
    max_pages: int,
    max_chars: int,
    cleanup: TextCleanup = "v1",
    max_seconds: float | None = None,
    engine: PdfEngine = "pypdf",
) -> ParsedDocument:
    if extension == ".pdf":
        return parse_pdf(
            data,
            max_pages=max_pages,
            max_chars=max_chars,
            cleanup=cleanup,
            max_seconds=max_seconds,
            engine=engine,
        )
    if extension in {".txt", ".md"}:
        return parse_text(data, markdown=extension == ".md", max_chars=max_chars)
    raise DocumentParseError(f"No parser for '{extension}' files.")


def parse_text(data: bytes, *, markdown: bool, max_chars: int) -> ParsedDocument:
    try:
        raw = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DocumentParseError("Text files must be UTF-8 encoded.") from exc
    text = clean_extracted_text(raw)
    if len(text) > max_chars:
        raise DocumentParseError(
            f"The document has more than {max_chars} characters of text.",
            details={"max_chars": max_chars},
        )
    if not text:
        raise EmptyDocument()
    return ParsedDocument(
        pages=[PageText(number=None, text=text)],
        title=_markdown_title(text) if markdown else _first_line_title(text),
        page_count=None,
    )


def _first_line_title(text: str) -> str | None:
    """A short first line that does not read like a sentence is used as the title."""
    first = text.split("\n", 1)[0].strip()
    if 3 <= len(first) <= 120 and not first.endswith((".", ":", ";", ",")) and "\n" in text:
        return first
    return None


def parse_pdf(
    data: bytes,
    *,
    max_pages: int,
    max_chars: int,
    cleanup: TextCleanup = "v1",
    max_seconds: float | None = None,
    clock: Callable[[], float] = monotonic,
    engine: PdfEngine = "pypdf",
) -> ParsedDocument:
    """Text of every page; ``cleanup="v2"`` also removes layout text (see ``pdf_cleanup``).

    ``max_seconds`` bounds the time spent extracting text; it is checked after every page, so
    one pathological page can still take longer, but a file cannot hold a worker page after
    page.
    """
    if engine == "pdfium":
        with _PDFIUM_LOCK:
            pages, title, page_count, markers = _pdfium_pages(
                data, max_pages, max_chars, max_seconds, clock
            )
    else:
        pages, title, page_count = _pypdf_pages(data, max_pages, max_chars, max_seconds, clock)
        markers = 0
    if cleanup == "v2":
        cleaned = clean_pdf_pages([page.text for page in pages])
        pages = [PageText(page.number, text) for page, text in zip(pages, cleaned, strict=True)]
    if not any(page.text for page in pages):
        raise EmptyDocument(
            "No extractable text was found. Scanned PDFs need OCR, which is not supported."
        )
    without_text = [
        page.number for page in pages if page.number is not None and not _has_text(page.text)
    ]
    return ParsedDocument(
        pages=pages,
        title=title,
        page_count=page_count,
        pages_without_text=without_text,
        footnote_markers=markers,
    )


def _check_page(
    number: int,
    page_count: int,
    total_chars: int,
    max_chars: int,
    started: float,
    max_seconds: float | None,
    clock: Callable[[], float],
) -> None:
    if max_seconds is not None and clock() - started > max_seconds:
        raise DocumentParseError(
            f"Text extraction stopped after {max_seconds:.0f} s at page {number} of "
            f"{page_count}. The PDF may be unusually complex; split it or raise the "
            "limit (GROUNDEDAI_MAX_PARSE_SECONDS).",
            details={"max_seconds": max_seconds, "page": number},
        )
    if total_chars > max_chars:
        raise DocumentParseError(
            f"The document has more than {max_chars} characters of text.",
            details={"max_chars": max_chars},
        )


def _check_page_count(page_count: int, max_pages: int) -> None:
    if page_count > max_pages:
        raise DocumentParseError(
            f"The PDF has {page_count} pages; the limit is {max_pages}.",
            details={"max_pages": max_pages},
        )


def _pdfium_pages(
    data: bytes,
    max_pages: int,
    max_chars: int,
    max_seconds: float | None,
    clock: Callable[[], float],
) -> tuple[list[PageText], str | None, int, int]:
    import pypdfium2 as pdfium

    from groundedai.ingestion.pdfium_text import page_text

    started = clock()
    try:
        document = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        if "password" in str(exc).lower():
            raise DocumentParseError("Password-protected PDFs are not supported.") from exc
        logger.info("pdf_parse_failed", extra={"error_type": type(exc).__name__})
        raise DocumentParseError(
            "The PDF could not be read. It may be damaged or malformed."
        ) from exc
    try:
        page_count = len(document)
        _check_page_count(page_count, max_pages)
        pages: list[PageText] = []
        total_chars = 0
        markers = 0
        for index in range(page_count):
            number = index + 1
            _check_page(number, page_count, total_chars, max_chars, started, max_seconds, clock)
            page = document[index]
            try:
                extracted = page_text(page)
            finally:
                page.close()
            text = clean_extracted_text(extracted.text)
            markers += extracted.footnote_markers
            total_chars += len(text)
            _check_page(number, page_count, total_chars, max_chars, started, None, clock)
            pages.append(PageText(number=number, text=text))
        title = _metadata_title(_pdfium_metadata_title(document))
    except GroundedAIError:
        raise
    except Exception as exc:  # malformed content inside pages
        logger.info("pdf_parse_failed", extra={"error_type": type(exc).__name__})
        raise DocumentParseError(
            "The PDF could not be read. It may be damaged or malformed."
        ) from exc
    finally:
        document.close()
    return pages, title, page_count, markers


def _pdfium_metadata_title(document: Any) -> object:
    try:
        return document.get_metadata_dict().get("Title")
    except Exception:  # metadata is optional and sometimes malformed
        return None


def _pypdf_pages(
    data: bytes,
    max_pages: int,
    max_chars: int,
    max_seconds: float | None,
    clock: Callable[[], float],
) -> tuple[list[PageText], str | None, int]:
    from pypdf import PdfReader
    from pypdf.errors import DependencyError

    started = clock()
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        # Some PDFs are "encrypted" with an empty user password (they open without one and
        # only restrict printing or copying); allow those only.
        if reader.is_encrypted:
            try:
                decrypted = reader.decrypt("")
            except DependencyError as exc:
                raise DocumentParseError(
                    "The PDF is encrypted with AES. Reading it needs the 'cryptography' "
                    "package, which this installation does not include."
                ) from exc
            if not decrypted:
                raise DocumentParseError("Password-protected PDFs are not supported.")
        page_count = len(reader.pages)
        _check_page_count(page_count, max_pages)
        pages: list[PageText] = []
        total_chars = 0
        for number, page in enumerate(reader.pages, start=1):
            _check_page(number, page_count, total_chars, max_chars, started, max_seconds, clock)
            text = clean_extracted_text(page.extract_text() or "")
            total_chars += len(text)
            _check_page(number, page_count, total_chars, max_chars, started, None, clock)
            pages.append(PageText(number=number, text=text))
        title = _pdf_title(reader)
    except GroundedAIError:
        raise
    except Exception as exc:  # pypdf raises many exception types on malformed input
        logger.info("pdf_parse_failed", extra={"error_type": type(exc).__name__})
        raise DocumentParseError(
            "The PDF could not be read. It may be damaged or malformed."
        ) from exc
    return pages, title, page_count


def _has_text(text: str) -> bool:
    return sum(1 for char in text if char.isalnum()) >= MIN_PAGE_TEXT_CHARS


def _pdf_title(reader: Any) -> str | None:
    try:
        metadata = reader.metadata
        title = metadata.title if metadata else None
    except Exception:  # metadata is optional and sometimes malformed
        return None
    return _metadata_title(title)


def _metadata_title(title: object) -> str | None:
    if not isinstance(title, str):
        return None
    return useful_title(clean_extracted_text(title).replace("\n", " "))


# PDF metadata titles that name no document: placeholders, or the file the PDF was made from.
PLACEHOLDER_TITLES = frozenset(
    [
        "untitled",
        "untitled document",
        "no title",
        "title",
        "document",
        "unknown",
        "none",
        "powerpoint presentation",
        "microsoft word document",
        "slide 1",
        "page 1",
    ]
)
PRODUCER_PREFIX_RE = re.compile(r"^\s*microsoft\s+(?:word|powerpoint|excel)\s*-\s*", re.IGNORECASE)
FILE_EXTENSION_RE = re.compile(
    r"\.(?:docx?|dotx?|pptx?|xlsx?|pdf|rtf|odt|tex|dvi|indd|qxd|pages|txt)\s*$", re.IGNORECASE
)
MIN_FILE_TITLE_WORDS = 3


def useful_title(raw: str) -> str | None:
    """The metadata title, or None when it names no document, so the file name is used.

    Drops placeholder titles ("untitled"), removes the "Microsoft Word - " prefix and a file
    extension that word processors leave in the title, and keeps what is left of such a file
    name only when it still has three words or more ("Microsoft Word - Document1.docx" gives
    None). Characters that could not be decoded (U+FFFD) are removed.
    """
    title = " ".join(raw.replace("�", " ").split())
    if title.casefold() in PLACEHOLDER_TITLES:
        return None
    stripped = FILE_EXTENSION_RE.sub("", PRODUCER_PREFIX_RE.sub("", title)).strip(" -_")
    if stripped != title and len(re.findall(r"[^\W\d_]{2,}", stripped)) < MIN_FILE_TITLE_WORDS:
        return None
    if not any(char.isalpha() for char in stripped) or stripped.casefold() in PLACEHOLDER_TITLES:
        return None
    return stripped[:MAX_TITLE_CHARS] or None


def _markdown_title(text: str) -> str | None:
    match = re.search(r"^#\s+(.+)$", text, flags=re.MULTILINE)
    if not match:
        return None
    return match.group(1).strip()[:MAX_TITLE_CHARS] or None
