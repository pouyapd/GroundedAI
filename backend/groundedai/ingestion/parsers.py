"""Text extraction from PDF and plain-text files.

Document content is treated as data only: nothing in a file is executed,
followed as an instruction or used to build a path. PDF parsing is bounded by
a page limit, a total character limit and a time limit.

Two PDF engines are available (``PdfEngine``): PDFium (default; faster, fewer spurious spaces
inside words, footnote markers kept apart from numbers, see ``pdfium_text``) and the pure-Python
pypdf (used where PDFium cannot run, such as the in-browser demo).

Pages without a text layer (scanned images, figures) are read with OCR when it is enabled and
available (``OcrOptions``, see ``ocr``). OCR text is checked page by page and recorded in
``ParsedDocument.ocr_pages``, so it is never presented as extracted text. Pages that still have
no text are listed in ``ParsedDocument.pages_without_text``, with the reason in
``ParsedDocument.ocr_note``, so the application can say which pages were not searched instead
of implying the whole file was.
"""

from __future__ import annotations

import io
import logging
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from time import monotonic
from typing import TYPE_CHECKING, Any, Literal

from groundedai.core.errors import DocumentParseError, EmptyDocument, GroundedAIError
from groundedai.core.text import clean_extracted_text
from groundedai.ingestion.pdf_cleanup import TextCleanup, clean_ocr_pages, clean_pdf_pages

if TYPE_CHECKING:
    from groundedai.ingestion.ocr import OcrEngine

logger = logging.getLogger(__name__)

MAX_TITLE_CHARS = 300
# A page whose extracted text has fewer letters or digits than this has no usable text layer.
MIN_PAGE_TEXT_CHARS = 1

PdfEngine = Literal["pdfium", "pypdf"]
# PDFium is not thread-safe; documents are parsed in worker threads.
_PDFIUM_LOCK = threading.Lock()


@dataclass(frozen=True, slots=True)
class OcrOptions:
    """How pages without a text layer are read. ``engine`` is None when OCR is off."""

    engine: OcrEngine | None
    min_confidence: float = 0.8
    dpi: int = 200
    max_pages: int = 50
    # Why OCR is not available (shown with the pages that were not searched).
    unavailable_reason: str | None = None
    # Pages read by OCR before (page number -> text), used as they are instead of reading the
    # page again (comparing editions and re-indexing re-read the stored file).
    known: dict[int, str] = field(default_factory=dict)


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
    # PDF pages (1-based) whose text was read by OCR, and why pages in ``pages_without_text``
    # were not read (OCR off, not installed, low confidence, page limit).
    ocr_pages: list[int] = field(default_factory=list)
    ocr_note: str | None = None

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
    ocr: OcrOptions | None = None,
) -> ParsedDocument:
    if extension == ".pdf":
        return parse_pdf(
            data,
            max_pages=max_pages,
            max_chars=max_chars,
            cleanup=cleanup,
            max_seconds=max_seconds,
            engine=engine,
            ocr=ocr,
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
    ocr: OcrOptions | None = None,
) -> ParsedDocument:
    """Text of every page; ``cleanup="v2"`` also removes layout text (see ``pdf_cleanup``).

    ``max_seconds`` bounds the time spent extracting text; it is checked after every page, so
    one pathological page can still take longer, but a file cannot hold a worker page after
    page. OCR (``ocr``) reads the pages without a text layer; it has its own page limit and is
    not counted against ``max_seconds``.
    """
    if engine == "pdfium":
        with _PDFIUM_LOCK:
            pages, title, page_count, markers = _pdfium_pages(
                data, max_pages, max_chars, max_seconds, clock
            )
    else:
        pages, title, page_count = _pypdf_pages(data, max_pages, max_chars, max_seconds, clock)
        markers = 0
    raw = [page.text for page in pages]
    if cleanup == "v2":
        cleaned = clean_pdf_pages(raw)
        pages = [PageText(page.number, text) for page, text in zip(pages, cleaned, strict=True)]
    without_text = [
        page.number for page in pages if page.number is not None and not _has_text(page.text)
    ]
    ocr_pages: list[int] = []
    note: str | None = None
    if without_text:
        read, note = _ocr_pages(data, without_text, ocr or OcrOptions(engine=None))
        if read:
            if cleanup == "v2":
                read = clean_ocr_pages(raw, [page.number for page in pages], read)
            pages = [
                PageText(page.number, read[page.number]) if page.number in read else page
                for page in pages
            ]
            ocr_pages = sorted(read)
            without_text = [number for number in without_text if number not in read]
            total = sum(len(page.text) for page in pages)
            if total > max_chars:
                raise DocumentParseError(
                    f"The document has more than {max_chars} characters of text.",
                    details={"max_chars": max_chars},
                )
    if not any(page.text for page in pages):
        raise EmptyDocument(f"No extractable text was found. {note}" if note else None)
    return ParsedDocument(
        pages=pages,
        title=title,
        page_count=page_count,
        pages_without_text=without_text,
        footnote_markers=markers,
        ocr_pages=ocr_pages,
        ocr_note=note if without_text else None,
    )


def _ocr_pages(
    data: bytes, numbers: list[int], options: OcrOptions
) -> tuple[dict[int, str], str | None]:
    """Text read by OCR for the given pages that pass the quality check, and a note on the
    pages that were not read (None when every page was)."""
    if options.engine is None:
        known = {number: options.known[number] for number in numbers if number in options.known}
        if len(known) == len(numbers):
            return known, None
        return known, options.unavailable_reason or (
            "OCR is off in this installation, so scanned pages are not read."
        )
    from groundedai.core.errors import ProviderUnavailable
    from groundedai.ingestion.ocr import acceptable

    read = {number: options.known[number] for number in numbers if number in options.known}
    low: list[int] = []
    attempted = [number for number in numbers if number not in read][: options.max_pages]
    for number in attempted:
        image = _render_page(data, number, options.dpi)
        try:
            result = options.engine.read(image)
        except ProviderUnavailable as exc:
            return read, f"OCR is not available: {exc}"
        if acceptable(result, options.min_confidence):
            read[number] = clean_extracted_text(result.text)
        else:
            low.append(number)
            logger.info(
                "ocr_page_rejected",
                extra={"page": number, "confidence": round(result.confidence, 3)},
            )
    notes = []
    if low:
        notes.append(
            f"OCR could not read {len(low)} page(s) reliably (confidence below "
            f"{options.min_confidence:.2f} or no text found)"
        )
    skipped = len(numbers) - len(read) - len(low)
    if skipped > 0:
        notes.append(
            f"OCR is limited to {options.max_pages} pages per document; "
            f"{skipped} scanned page(s) were not read"
        )
    return read, ("; ".join(notes) + ".") if notes else None


def _render_page(data: bytes, number: int, dpi: int) -> Any:
    """The page as an RGB image array (PDFium renders; OCR runs outside the lock)."""
    import pypdfium2 as pdfium

    with _PDFIUM_LOCK:
        document = pdfium.PdfDocument(data)
        try:
            page = document[number - 1]
            try:
                bitmap = page.render(scale=dpi / 72)
                return bitmap.to_numpy().copy()
            finally:
                page.close()
        finally:
            document.close()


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

    from groundedai.ingestion.pdfium_text import cover_title, document_title, page_text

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
        cover: str | None = None
        for index in range(page_count):
            number = index + 1
            _check_page(number, page_count, total_chars, max_chars, started, max_seconds, clock)
            page = document[index]
            try:
                extracted = page_text(page)
                if index == 0:
                    cover = cover_title(page)
            finally:
                page.close()
            text = clean_extracted_text(extracted.text)
            markers += extracted.footnote_markers
            total_chars += len(text)
            _check_page(number, page_count, total_chars, max_chars, started, None, clock)
            pages.append(PageText(number=number, text=text))
        title = document_title(_metadata_title(_pdfium_metadata_title(document)), cover)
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
