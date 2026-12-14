"""Document and chunk schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

DOCUMENT_ID_PATTERN = r"^doc_[0-9a-f]{20}$"
DocumentId = Annotated[str, StringConstraints(pattern=DOCUMENT_ID_PATTERN)]


class IndexDifferenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    setting: str = Field(description="e.g. 'text clean-up', 'chunk size', 'embedding model'")
    indexed: str = Field(description="The value the document was indexed with")
    current: str = Field(description="The value the current settings use")


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    filename: str
    media_type: str
    size_bytes: int
    sha256: str
    status: str = Field(description="pending | processing | ready | failed")
    error_code: str | None = None
    error_message: str | None = None
    page_count: int | None = None
    pages_without_text: list[int] | None = Field(
        default=None,
        description="PDF pages with no text after extraction and OCR (scanned pages OCR could "
        "not read reliably, figures, blank pages, or OCR off). They are not searched. Null for "
        "text files and for documents indexed before this was recorded.",
    )
    unsearched_reason: str | None = Field(
        default=None,
        description="Why the pages in pages_without_text were not read by OCR, when known.",
    )
    ocr_pages: list[int] | None = Field(
        default=None,
        description="PDF pages whose text was read by OCR (recognised from the page image, "
        "not extracted from a text layer; check quotes from them against the page).",
    )
    char_count: int | None = None
    chunk_count: int
    embedding_model: str | None = None
    chunking: dict[str, Any] | None = None
    attempts: int
    created_at: datetime
    updated_at: datetime
    source_stored: bool | None = Field(
        default=None,
        description="Whether the original file is still stored, so re-ingestion is possible. "
        "False after a file that could not be read was discarded.",
    )
    index_differences: list[IndexDifferenceOut] | None = Field(
        default=None,
        description="For a ready document: the recorded index settings that differ from the "
        "current ones (empty when it is current). Null for documents that are not ready.",
    )


class DocumentList(BaseModel):
    items: list[DocumentOut]
    total: int
    offset: int
    limit: int


class ChunkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    chunk_index: int
    text: str
    char_start: int
    char_end: int
    page_start: int | None = None
    page_end: int | None = None


class ChunkList(BaseModel):
    items: list[ChunkOut]
    total: int
    offset: int
    limit: int


class DifferenceCountOut(IndexDifferenceOut):
    documents: int


class ReindexOutcomeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: str
    title: str
    result: Literal["reindexed", "current", "skipped", "failed"]
    detail: str
    code: str | None = None


class ReindexJobOut(BaseModel):
    id: str
    state: Literal["running", "finished"]
    started_at: datetime
    finished_at: datetime | None = None
    total: int
    done: int
    reindexed: int
    already_current: int
    skipped: list[ReindexOutcomeOut]
    failed: list[ReindexOutcomeOut] = Field(
        description="Documents whose re-indexing failed; each keeps its previous index."
    )
    processing_id: str | None = None
    processing_title: str | None = None


class ReindexStatus(BaseModel):
    """Ready documents indexed with older settings, and the bulk re-indexing job."""

    ready: int
    current: int
    outdated: int
    outdated_without_source: int = Field(
        description="Outdated documents whose original file is not stored (upload them again)."
    )
    differences: list[DifferenceCountOut]
    job: ReindexJobOut | None = Field(
        default=None, description="The running job, or the last one since the server started."
    )


class EditionComparisonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    old_document_id: DocumentId = Field(description="The earlier edition")
    new_document_id: DocumentId = Field(description="The later edition")


class ComparedDocumentOut(BaseModel):
    id: str
    title: str
    filename: str
    sha256: str
    pages: int
    pages_without_text: list[int] = Field(
        default_factory=list,
        description="Pages that gave no text (scanned without OCR, a figure or blank): nothing on "
        "them was compared",
    )


class EditionChangeOut(BaseModel):
    kind: Literal[
        "added", "removed", "modified", "footnote_number", "abbreviation", "numbering"
    ] = Field(
        description="footnote_number: the wordings differ only in footnote numbers (the "
        "footnotes were renumbered); abbreviation: only a term is written as the abbreviation "
        "the document defines for it, or the other way round; numbering: only a leading "
        "section number differs or is missing. These are listed apart, as they rarely change "
        "the meaning"
    )
    old_text: str = Field(description="Text of the earlier edition (empty when added)")
    new_text: str = Field(description="Text of the later edition (empty when removed)")
    old_pages: list[int] = Field(description="Pages of the earlier edition the text is on")
    new_pages: list[int] = Field(description="Pages of the later edition the text is on")
    similarity: float = Field(description="Word similarity of a modified pair (0 to 1)")
    signals: list[str] = Field(
        description="What differs that often matters: figures, obligation wording, negation, "
        "device classes, references. A hint for the reviewer, not a judgement."
    )


class EditionComparisonOut(BaseModel):
    old_document: ComparedDocumentOut
    new_document: ComparedDocumentOut
    counts: dict[str, int] = Field(
        description="Changes by kind: added, removed, modified, footnote_number, abbreviation, "
        "numbering"
    )
    unchanged_sentences: int
    moved_sentences: int = Field(description="Sentences that only moved (not listed as changes)")
    edition_labels: int = Field(
        description="Cover lines and sentences whose only difference is an edition label or date "
        "(not listed as changes)"
    )
    truncated: bool = Field(
        default=False,
        description="The time limit for pairing changed sentences ran out: some changed "
        "sentences are listed as removed and added instead of modified",
    )
    changes: list[EditionChangeOut]
    method: str
    limitations: list[str]
