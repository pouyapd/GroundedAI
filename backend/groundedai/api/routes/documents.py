"""Document upload, listing, inspection, re-ingestion and deletion."""

from __future__ import annotations

import logging
import threading
from collections.abc import Sequence
from typing import Annotated, Any, Literal

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Path,
    Query,
    Response,
    UploadFile,
)

from groundedai.api.deps import (
    PrincipalDep,
    ServicesDep,
    rate_limit,
    require_api_key,
    require_operator,
)
from groundedai.comparison.editions import MAX_SENTENCES, ComparisonTooLarge, compare
from groundedai.core.errors import InvalidInput, NotFound, PayloadTooLarge, ServerBusy
from groundedai.persistence.db import session_scope
from groundedai.persistence.models import DocumentRow, DocumentStatus
from groundedai.persistence.repositories import ChunkRepository, DocumentRepository
from groundedai.schemas.documents import (
    DOCUMENT_ID_PATTERN,
    ChunkList,
    ChunkOut,
    ComparedDocumentOut,
    DifferenceCountOut,
    DocumentList,
    DocumentOut,
    EditionChangeOut,
    EditionComparisonOut,
    EditionComparisonRequest,
    IndexDifferenceOut,
    ReindexJobOut,
    ReindexOutcomeOut,
    ReindexStatus,
)
from groundedai.services.container import Services
from groundedai.services.reindex_service import ReindexJob

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["documents"], dependencies=[Depends(require_api_key)])

DocumentIdPath = Annotated[str, Path(pattern=DOCUMENT_ID_PATTERN)]
_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "Missing or invalid API key"},
    403: {"description": "The endpoint needs the operator key"},
    404: {"description": "Unknown document (or a document of another tenant)"},
    409: {"description": "Duplicate document or document busy"},
    413: {"description": "File too large"},
    415: {"description": "Unsupported file type"},
    422: {"description": "Invalid or unparseable file"},
    429: {"description": "Rate limit exceeded"},
}


def _document_out(services: Services, row: DocumentRow) -> DocumentOut:
    out = DocumentOut.model_validate(row)
    out.source_stored = services.ingestion.source_stored(row)
    if row.status == DocumentStatus.READY:
        out.index_differences = [
            IndexDifferenceOut.model_validate(difference)
            for difference in services.ingestion.index_differences(row)
        ]
    return out


def _job_out(job: ReindexJob) -> ReindexJobOut:
    return ReindexJobOut(
        id=job.id,
        state=job.state,
        started_at=job.started_at,
        finished_at=job.finished_at,
        total=job.total,
        done=job.done,
        reindexed=job.reindexed,
        already_current=job.already_current,
        skipped=[ReindexOutcomeOut.model_validate(item) for item in job.skipped],
        failed=[ReindexOutcomeOut.model_validate(item) for item in job.failed],
        processing_id=job.processing_id,
        processing_title=job.processing_title,
    )


def _reindex_status(services: Services) -> ReindexStatus:
    summary = services.reindex.summary()
    job = services.reindex.job
    return ReindexStatus(
        ready=summary.ready,
        current=summary.current,
        outdated=summary.outdated,
        outdated_without_source=summary.outdated_without_source,
        differences=[DifferenceCountOut.model_validate(item) for item in summary.differences],
        job=_job_out(job) if job else None,
    )


def _process_in_background(services: Services, document_id: str) -> None:
    try:
        services.ingestion.process(document_id)
    except NotFound:
        logger.info("document_deleted_before_processing", extra={"document_id": document_id})


@router.post(
    "",
    status_code=202,
    response_model=DocumentOut,
    summary="Upload a PDF, .txt or .md document for ingestion",
    responses={k: v for k, v in _ERRORS.items() if k not in (403, 404)},
    dependencies=[Depends(rate_limit("upload"))],
)
def upload_document(
    services: ServicesDep,
    principal: PrincipalDep,
    background: BackgroundTasks,
    file: Annotated[UploadFile, File(description="PDF, plain text or Markdown")],
    title: Annotated[str | None, Form(max_length=300)] = None,
) -> DocumentOut:
    # Read at most one byte past the limit; validation rejects anything larger.
    data = file.file.read(services.settings.max_upload_bytes + 1)
    row = services.ingestion.register_upload(
        file.filename or "",
        file.content_type,
        data,
        title=title.strip() if title else None,
        tenant=principal.tenant,
    )
    background.add_task(_process_in_background, services, row.id)
    return _document_out(services, row)


@router.get(
    "",
    response_model=DocumentList,
    summary="List your documents (newest first)",
    dependencies=[Depends(rate_limit("read"))],
)
def list_documents(
    services: ServicesDep,
    principal: PrincipalDep,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    status: Literal["pending", "processing", "ready", "failed"] | None = None,
) -> DocumentList:
    with session_scope(services.session_factory) as session:
        rows, total = DocumentRepository(session, principal.tenant).page(
            offset=offset, limit=limit, status=status
        )
        items = [_document_out(services, row) for row in rows]
    return DocumentList(items=items, total=total, offset=offset, limit=limit)


@router.get(
    "/reindex",
    response_model=ReindexStatus,
    summary="Documents indexed with older settings, and the bulk re-indexing job (operator)",
    responses={403: _ERRORS[403]},
    dependencies=[Depends(require_operator)],
)
def reindex_status(services: ServicesDep) -> ReindexStatus:
    return _reindex_status(services)


@router.post(
    "/reindex",
    status_code=202,
    response_model=ReindexStatus,
    summary="Re-index every ready document indexed with older settings (operator)",
    description="Starts one background job (or returns the running one). Each document stays "
    "searchable with its previous chunks until its new chunks are written in one transaction; "
    "a document whose re-indexing fails keeps its previous index. Running it again only "
    "touches documents that are still outdated.",
    responses={403: _ERRORS[403], 429: _ERRORS[429]},
    dependencies=[Depends(require_operator), Depends(rate_limit("upload"))],
)
def start_reindex(services: ServicesDep, background: BackgroundTasks) -> ReindexStatus:
    job, started = services.reindex.start()
    if started and job is not None:
        background.add_task(services.reindex.run, job)
    return _reindex_status(services)


COMPARISON_METHOD = (
    "Sentences of both editions, read again from the stored files, aligned word by word after "
    "running headers, page numbers, contents pages and footnote markers are left out. Changed "
    "sentences are paired when their words are at least half alike, wherever they stand; a "
    "sentence that only moved, or now stands inside a longer one, is counted, not listed. A pair "
    "that differs only in footnote numbers, or only in a term written as the abbreviation the "
    "document defines, is listed apart."
)
COMPARISON_LIMITATIONS = [
    "Textual comparison: it shows what was reworded, added or removed, not whether a change "
    "matters for a particular device or obligation.",
    "Tables, figures and scanned pages are compared only as the text the PDF extraction gives "
    "(nothing for pages without text).",
    "Signals (figures, obligation words, negation, classes, references) point to changes worth "
    "reading first; a change without a signal can still change the meaning.",
    "The comparison does not decide which edition applies; check the publication status of each "
    "document.",
]


_SLOTS: dict[int, threading.BoundedSemaphore] = {}
_SLOTS_LOCK = threading.Lock()


def _comparison_slots(limit: int) -> threading.BoundedSemaphore:
    """One semaphore per configured limit: at most ``limit`` comparisons run at once."""
    with _SLOTS_LOCK:
        if limit not in _SLOTS:
            _SLOTS[limit] = threading.BoundedSemaphore(limit)
        return _SLOTS[limit]


@router.post(
    "/compare",
    response_model=EditionComparisonOut,
    summary="Compare two editions of a document: added, removed and changed passages with pages",
    responses={404: _ERRORS[404], 409: _ERRORS[409], 422: _ERRORS[422], 429: _ERRORS[429]},
    dependencies=[Depends(rate_limit("compare"))],
)
def compare_editions(
    services: ServicesDep, principal: PrincipalDep, request: EditionComparisonRequest
) -> EditionComparisonOut:
    if request.old_document_id == request.new_document_id:
        raise InvalidInput("Choose two different documents to compare.")
    # Both documents are checked (tenant, status) before any work is queued.
    services.ingestion.get(request.old_document_id, principal.tenant)
    services.ingestion.get(request.new_document_id, principal.tenant)
    slots = _comparison_slots(services.settings.max_concurrent_comparisons)
    if not slots.acquire(blocking=False):
        raise ServerBusy("Another comparison is running. Try again shortly.")
    try:
        # PDFium marks footnote references as superscripts, so a renumbered footnote is never
        # confused with a changed figure, whatever engine the index was built with.
        old_row, old_pages = services.ingestion.document_pages(
            request.old_document_id, principal.tenant, engine="pdfium"
        )
        new_row, new_pages = services.ingestion.document_pages(
            request.new_document_id, principal.tenant, engine="pdfium"
        )
        try:
            result = compare(old_pages, new_pages)
        except ComparisonTooLarge as exc:
            raise PayloadTooLarge(
                f"A document is too long to compare ({exc.sentences} sentences; the limit is "
                f"{MAX_SENTENCES} per edition).",
                details={"sentences": exc.sentences, "limit": MAX_SENTENCES},
            ) from exc
    finally:
        slots.release()

    def described(row: DocumentRow, pages: Sequence[tuple[int | None, str]]) -> ComparedDocumentOut:
        return ComparedDocumentOut(
            id=row.id,
            title=row.title,
            filename=row.filename,
            sha256=row.sha256,
            pages=len(pages),
            pages_without_text=[n for n, text in pages if n is not None and not text.strip()],
        )

    return EditionComparisonOut(
        old_document=described(old_row, old_pages),
        new_document=described(new_row, new_pages),
        counts=result.counts(),
        unchanged_sentences=result.unchanged,
        moved_sentences=result.moved,
        edition_labels=result.edition_labels,
        truncated=result.truncated,
        changes=[
            EditionChangeOut(
                kind=change.kind,
                old_text=change.old_text,
                new_text=change.new_text,
                old_pages=list(change.old_pages),
                new_pages=list(change.new_pages),
                similarity=change.similarity,
                signals=list(change.signals),
            )
            for change in result.changes
        ],
        method=COMPARISON_METHOD,
        limitations=COMPARISON_LIMITATIONS,
    )


@router.get(
    "/{document_id}",
    response_model=DocumentOut,
    summary="Document metadata and ingestion status",
    responses={404: _ERRORS[404]},
    dependencies=[Depends(rate_limit("read"))],
)
def get_document(
    services: ServicesDep, principal: PrincipalDep, document_id: DocumentIdPath
) -> DocumentOut:
    return _document_out(services, services.ingestion.get(document_id, principal.tenant))


def _ascii_filename(name: str) -> str:
    """A file name safe inside a Content-Disposition header (the stored name is user input)."""
    cleaned = "".join(ch if ch.isascii() and (ch.isalnum() or ch in "._- ") else "_" for ch in name)
    return cleaned.strip(" .")[:120] or "document"


@router.get(
    "/{document_id}/file",
    summary="The original uploaded file, for opening it at a quoted page",
    responses={404: _ERRORS[404], 429: _ERRORS[429]},
    dependencies=[Depends(rate_limit("read"))],
)
def download_document(
    services: ServicesDep, principal: PrincipalDep, document_id: DocumentIdPath
) -> Response:
    row, data = services.ingestion.original_file(document_id, principal.tenant)
    return Response(
        content=data,
        media_type=row.media_type,
        headers={
            "Content-Disposition": f'inline; filename="{_ascii_filename(row.filename)}"',
            "X-Content-Type-Options": "nosniff",
            # The file is the uploader's content: it may never run scripts in the app's origin.
            "Content-Security-Policy": "sandbox; default-src 'none'",
            "Cache-Control": "private, no-store",
        },
    )


@router.get(
    "/{document_id}/chunks",
    response_model=ChunkList,
    summary="Inspect the indexed chunks of a document",
    responses={404: _ERRORS[404]},
    dependencies=[Depends(rate_limit("read"))],
)
def list_chunks(
    services: ServicesDep,
    principal: PrincipalDep,
    document_id: DocumentIdPath,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ChunkList:
    services.ingestion.get(document_id, principal.tenant)
    with session_scope(services.session_factory) as session:
        rows, total = ChunkRepository(session).list_for_document(
            document_id, offset=offset, limit=limit
        )
        items = [ChunkOut.model_validate(row) for row in rows]
    return ChunkList(items=items, total=total, offset=offset, limit=limit)


@router.post(
    "/{document_id}/reingest",
    status_code=202,
    response_model=DocumentOut,
    summary="Re-run ingestion (e.g. after a failure or a configuration change)",
    responses={404: _ERRORS[404], 409: _ERRORS[409], 429: _ERRORS[429]},
    dependencies=[Depends(rate_limit("upload"))],
)
def reingest_document(
    services: ServicesDep,
    principal: PrincipalDep,
    background: BackgroundTasks,
    document_id: DocumentIdPath,
) -> DocumentOut:
    row = services.ingestion.prepare_reingest(document_id, principal.tenant)
    background.add_task(_process_in_background, services, row.id)
    return _document_out(services, row)


@router.delete(
    "/{document_id}",
    status_code=204,
    summary="Delete a document, its chunks and its stored file",
    responses={404: _ERRORS[404], 409: _ERRORS[409], 429: _ERRORS[429]},
    dependencies=[Depends(rate_limit("read"))],
)
def delete_document(
    services: ServicesDep, principal: PrincipalDep, document_id: DocumentIdPath
) -> Response:
    services.ingestion.delete(document_id, principal.tenant)
    return Response(status_code=204)
