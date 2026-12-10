import { useCallback, useEffect, useRef, useState, type DragEvent, type FormEvent } from "react";

import { ApiError } from "../api/client";
import type { ChunkOut, DocumentOut, Page } from "../api/types";
import { Badge, DocumentStatusBadge } from "../components/Badge";
import { Banner, EmptyState, Loading } from "../components/Banner";
import { ErrorBanner } from "../components/ErrorBanner";
import { differenceText, ReindexPanel } from "../components/ReindexPanel";
import { useApp } from "../context";
import { openDocument } from "../lib/files";
import { formatBytes, formatDate, pageList, pageRange } from "../lib/format";

const PAGE_SIZE = 20;

type UploadState = "waiting" | "uploading" | "uploaded" | "refused" | "failed";

interface QueuedFile {
  file: File;
  state: UploadState;
  message?: string;
}

const UPLOAD_STATES: Record<UploadState, { tone: "neutral" | "info" | "good" | "critical"; label: string }> = {
  waiting: { tone: "neutral", label: "Ready to upload" },
  uploading: { tone: "info", label: "Uploading" },
  uploaded: { tone: "good", label: "Uploaded" },
  refused: { tone: "critical", label: "Not uploaded" },
  failed: { tone: "critical", label: "Failed" },
};
// The server asks to wait when uploads come too fast; a longer wait is reported instead.
const MAX_WAIT_S = 70;

export function validateFile(file: File, allowed: string[], maxBytes: number): string | null {
  const extension = file.name.includes(".") ? `.${file.name.split(".").pop()?.toLowerCase()}` : "";
  if (!allowed.includes(extension)) return `Unsupported file type. Allowed: ${allowed.join(", ")}.`;
  if (file.size === 0) return "The file is empty.";
  if (file.size > maxBytes) return `The file is larger than ${formatBytes(maxBytes)}.`;
  return null;
}

export function DocumentsPage() {
  const { api, status, askAbout, whoami } = useApp();
  const readOnly = api.mode === "static-demo";
  const [page, setPage] = useState<Page<DocumentOut> | null>(null);
  const [offset, setOffset] = useState(0);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [queue, setQueue] = useState<QueuedFile[]>([]);
  const [title, setTitle] = useState("");
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [openChunks, setOpenChunks] = useState<{ id: string; chunks: ChunkOut[]; total: number } | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const allowed = status?.limits.allowed_extensions ?? [".pdf", ".txt", ".md"];
  const maxBytes = status?.limits.max_upload_bytes ?? 10 * 1024 * 1024;

  const [reloadToken, setReloadToken] = useState(0);
  const load = useCallback(() => setReloadToken((token) => token + 1), []);

  useEffect(() => {
    let cancelled = false;
    api
      .listDocuments(offset, PAGE_SIZE)
      .then((result) => {
        if (cancelled) return;
        setPage(result);
        setLoadError(null);
      })
      .catch((error: unknown) => {
        if (!cancelled) setLoadError(error);
      });
    return () => {
      cancelled = true;
    };
  }, [api, offset, reloadToken]);

  const busy = page?.items.some((doc) => doc.status === "pending" || doc.status === "processing") ?? false;
  useEffect(() => {
    if (!busy) return;
    const timer = window.setInterval(load, 2000);
    return () => window.clearInterval(timer);
  }, [busy, load]);

  function choose(selected: FileList | null) {
    if (uploading || !selected || selected.length === 0) return;
    setQueue(
      [...selected].map((file) => {
        const problem = validateFile(file, allowed, maxBytes);
        return problem ? { file, state: "refused", message: problem } : { file, state: "waiting" };
      }),
    );
    setTitle("");
    if (inputRef.current) inputRef.current.value = "";
  }

  const toUpload = queue.filter((item) => item.state === "waiting" || item.state === "failed").length;

  /** One file after the other: each has its own result, and one refused file stops no other. */
  async function onUpload(event: FormEvent) {
    event.preventDefault();
    if (uploading || toUpload === 0) return;
    setUploading(true);
    const set = (file: File, change: Partial<QueuedFile>) =>
      setQueue((current) => current.map((item) => (item.file === file ? { ...item, message: undefined, ...change } : item)));
    for (const { file, state } of queue) {
      if (state !== "waiting" && state !== "failed") continue;
      set(file, { state: "uploading" });
      for (;;) {
        try {
          await api.uploadDocument(file, queue.length === 1 ? title.trim() || undefined : undefined);
          set(file, { state: "uploaded" });
          setOffset(0);
          load();
        } catch (error) {
          const wait = error instanceof ApiError && error.code === "rate_limited" ? error.details["retry_after_s"] : null;
          if (typeof wait === "number" && wait <= MAX_WAIT_S) {
            set(file, { state: "uploading", message: `The upload limit is reached; continuing in ${wait} s.` });
            await new Promise((resolve) => window.setTimeout(resolve, wait * 1000));
            continue;
          }
          const duplicate = error instanceof ApiError && error.code === "duplicate_document";
          set(file, {
            state: duplicate ? "refused" : "failed",
            message: error instanceof Error ? error.message : "The upload failed.",
          });
        }
        break;
      }
    }
    setUploading(false);
  }

  async function act(action: () => Promise<unknown>) {
    try {
      await action();
      load();
    } catch (error) {
      setLoadError(error);
    }
  }

  async function toggleChunks(documentId: string) {
    if (openChunks?.id === documentId) {
      setOpenChunks(null);
      return;
    }
    try {
      const chunks = await api.listChunks(documentId);
      setOpenChunks({ id: documentId, chunks: chunks.items, total: chunks.total });
    } catch (error) {
      setLoadError(error);
    }
  }

  async function moreChunks() {
    if (!openChunks) return;
    try {
      const page = await api.listChunks(openChunks.id, openChunks.chunks.length);
      setOpenChunks({ ...openChunks, chunks: [...openChunks.chunks, ...page.items], total: page.total });
    } catch (error) {
      setLoadError(error);
    }
  }

  function onDrop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    choose(event.dataTransfer.files);
  }

  return (
    <>
      <div>
        <h1 className="page-title">Documents</h1>
        <p className="page-intro">
          Upload PDF, plain-text or Markdown files. Their text is read page by page, so that every answer can
          name the page it comes from. A page that cannot be read is listed with the document.
          {api.mode === "browser"
            ? " In this demo everything happens in your browser: files are processed in this tab, are not uploaded anywhere, and are gone when you close it or reset the demo."
            : ""}
        </p>
      </div>

      {readOnly ? (
        <Banner tone="info" title="Uploads are disabled in the static demo">
          The list below shows the sample corpus that was indexed when the demo was recorded.
        </Banner>
      ) : (
        <form className="card" onSubmit={onUpload} aria-label="Upload a document">
          <div
            className={dragging ? "dropzone active" : "dropzone"}
            onDragOver={(event) => {
              event.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
          >
            <p style={{ margin: "0 0 8px" }}>Drag files here, or</p>
            <label className="btn" htmlFor="file-input">
              Choose files
            </label>
            <input
              id="file-input"
              ref={inputRef}
              className="sr-only"
              type="file"
              multiple
              accept={allowed.join(",")}
              onChange={(event) => choose(event.target.files)}
            />
            <p className="small muted" style={{ margin: "8px 0 0" }}>
              {allowed.join(", ")} · up to {formatBytes(maxBytes)}
            </p>
          </div>
          {queue.length > 0 ? (
            <>
              <ul className="upload-list" aria-label="Files to upload">
                {queue.map((item) => (
                  <li key={`${item.file.name}-${item.file.size}-${item.file.lastModified}`}>
                    <span className="upload-name">
                      {item.file.name} <span className="muted small">({formatBytes(item.file.size)})</span>
                    </span>
                    <Badge tone={UPLOAD_STATES[item.state].tone}>{UPLOAD_STATES[item.state].label}</Badge>
                    {item.message ? (
                      <span
                        className={item.state === "uploading" ? "small secondary" : "small error-text"}
                        role={item.state === "uploading" ? "status" : "alert"}
                      >
                        {item.message}
                      </span>
                    ) : null}
                  </li>
                ))}
              </ul>
              <div className="controls-row" style={{ marginTop: 12 }}>
                {queue.length === 1 && toUpload === 1 ? (
                  <div className="field" style={{ flex: 1 }}>
                    <label htmlFor="doc-title">Title (optional)</label>
                    <input id="doc-title" type="text" value={title} maxLength={300} onChange={(e) => setTitle(e.target.value)} />
                  </div>
                ) : null}
                {toUpload > 0 || uploading ? (
                  <button type="submit" className="btn btn-primary" disabled={uploading}>
                    {uploading ? <span className="spinner" /> : null}{" "}
                    {queue.some((item) => item.state === "failed")
                      ? "Try again"
                      : queue.length === 1
                        ? "Upload"
                        : `Upload ${toUpload} files`}
                  </button>
                ) : null}
                {!uploading ? (
                  <button type="button" className="btn" onClick={() => setQueue([])}>
                    Clear
                  </button>
                ) : null}
              </div>
            </>
          ) : null}
        </form>
      )}

      {loadError ? <ErrorBanner error={loadError} onRetry={load} /> : null}
      {whoami?.role === "admin" ? (
        <ReindexPanel api={api} reloadToken={reloadToken} readOnly={readOnly} onFinished={load} />
      ) : null}

      <section className="card" aria-labelledby="docs-heading">
        <div className="card-header">
          <h2 id="docs-heading">Your documents</h2>
          <span className="small muted">
            {page ? `${page.total} total` : ""} {busy ? "· updating" : ""}
          </span>
        </div>
        {!page && !loadError ? <Loading /> : null}
        {page && page.total === 0 ? (
          <EmptyState title="No documents yet">
            <p className="small">
              Upload the documents you work with, for example a regulation and the guidance on it. With two editions of
              one document, the Compare page lists what changed between them.
            </p>
          </EmptyState>
        ) : null}
        {page && page.items.length > 0 ? (
          <div className="table-wrap">
            <table className="documents-table" role="table">
              <thead role="rowgroup">
                <tr role="row">
                  <th role="columnheader">Title</th>
                  <th role="columnheader">Status</th>
                  <th role="columnheader" className="num">Pages</th>
                  <th role="columnheader" className="num">Passages</th>
                  <th role="columnheader" className="num">Size</th>
                  <th role="columnheader">Added</th>
                  <th role="columnheader">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody role="rowgroup">
                {page.items.map((doc) => (
                  <DocumentRow
                    key={doc.id}
                    doc={doc}
                    readOnly={readOnly}
                    chunks={openChunks?.id === doc.id ? openChunks.chunks : null}
                    chunkTotal={openChunks?.id === doc.id ? openChunks.total : 0}
                    onMoreChunks={() => void moreChunks()}
                    onToggleChunks={() => void toggleChunks(doc.id)}
                    onAsk={() => askAbout(doc.id)}
                    onOpen={api.documentFile ? () => void act(() => openDocument(api, doc.id, null)) : undefined}
                    onReingest={() => void act(() => api.reingestDocument(doc.id))}
                    onDelete={() => {
                      if (window.confirm(`Delete "${doc.title}"? The file and its text are removed.`)) void act(() => api.deleteDocument(doc.id));
                    }}
                  />
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
        {page && page.total > PAGE_SIZE ? (
          <div className="controls-row" style={{ marginTop: 12, justifyContent: "flex-end" }}>
            <button type="button" className="btn btn-small" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>
              Previous
            </button>
            <span className="small muted">
              {offset + 1}–{Math.min(offset + PAGE_SIZE, page.total)} of {page.total}
            </span>
            <button type="button" className="btn btn-small" disabled={offset + PAGE_SIZE >= page.total} onClick={() => setOffset(offset + PAGE_SIZE)}>
              Next
            </button>
          </div>
        ) : null}
      </section>
    </>
  );
}

function DocumentRow({
  doc,
  readOnly,
  chunks,
  chunkTotal,
  onMoreChunks,
  onToggleChunks,
  onAsk,
  onOpen,
  onReingest,
  onDelete,
}: {
  doc: DocumentOut;
  readOnly: boolean;
  chunks: ChunkOut[] | null;
  chunkTotal: number;
  onMoreChunks: () => void;
  onToggleChunks: () => void;
  onAsk: () => void;
  /** Absent when the deployment does not hand out originals. */
  onOpen?: () => void;
  onReingest: () => void;
  onDelete: () => void;
}) {
  const settled = doc.status === "ready" || doc.status === "failed";
  return (
    <>
      <tr role="row">
        <td role="cell" className="document-name">
          <div style={{ fontWeight: 600 }}>{doc.title}</div>
          <div className="small muted">
            {onOpen && doc.source_stored !== false ? (
              <button type="button" className="btn-link" onClick={onOpen} aria-label={`Open ${doc.filename}`}>
                {doc.filename}
              </button>
            ) : (
              doc.filename
            )}
          </div>
          {doc.index_differences && doc.index_differences.length > 0 ? (
            <div className="small" style={{ color: "var(--warning-ink)" }}>
              Indexed with older settings: {doc.index_differences.map(differenceText).join("; ")}
            </div>
          ) : null}
          {doc.status === "ready" && doc.pages_without_text && doc.pages_without_text.length > 0 ? (
            <div className="small" style={{ color: "var(--warning-ink)" }}>
              Not searched: {pageList(doc.pages_without_text)} {doc.pages_without_text.length === 1 ? "has" : "have"} no
              text (scanned image that OCR did not read, figure or blank page).
              {doc.unsearched_reason ? ` ${doc.unsearched_reason}` : ""}
            </div>
          ) : null}
          {doc.status === "ready" && doc.ocr_pages && doc.ocr_pages.length > 0 ? (
            <div className="small muted">
              Read by OCR: {pageList(doc.ocr_pages)}. Quotes from {doc.ocr_pages.length === 1 ? "this page" : "these pages"} are
              marked in answers; check them against the page.
            </div>
          ) : null}
          {doc.status === "failed" && doc.error_message ? (
            <div className="small" style={{ color: "var(--critical-ink)" }}>
              {doc.error_message}
            </div>
          ) : null}
        </td>
        <td role="cell">
          <DocumentStatusBadge status={doc.status} />
        </td>
        <td role="cell" className="num" data-label="Pages">{doc.page_count ?? "–"}</td>
        <td role="cell" className="num" data-label="Passages">{doc.chunk_count}</td>
        <td role="cell" className="num" data-label="Size">{formatBytes(doc.size_bytes)}</td>
        <td role="cell" className="small" data-label="Added">{formatDate(doc.created_at)}</td>
        <td role="cell" className="document-actions">
          {!readOnly ? (
            <>
              <button
                type="button"
                className="btn btn-small btn-primary"
                onClick={onAsk}
                disabled={doc.status !== "ready"}
                aria-label={`Ask about ${doc.title}`}
              >
                Ask
              </button>{" "}
              <button type="button" className="btn btn-small" onClick={onToggleChunks} disabled={doc.status !== "ready"}>
                {chunks ? "Hide text" : "Show text"}
              </button>{" "}
              <button
                type="button"
                className="btn btn-small"
                onClick={onReingest}
                disabled={!settled || doc.source_stored === false}
                title={doc.source_stored === false ? "The file was not kept; upload it again to retry." : "Read the file again, for example after an update or a failure"}
              >
                Read again
              </button>{" "}
              <button type="button" className="btn btn-small btn-danger" onClick={onDelete} disabled={doc.status === "processing"}>
                Delete
              </button>
            </>
          ) : null}
        </td>
      </tr>
      {chunks ? (
        <tr role="row">
          <td role="cell" colSpan={7}>
            <div className="source-list">
              <p className="small muted" role="status">
                Showing {chunks.length} of {chunkTotal} passages
              </p>
              {chunks.map((chunk) => (
                <div key={chunk.id} className="source">
                  <div className="source-head">
                    <span className="source-label">#{chunk.chunk_index}</span>
                    <span className="small muted">{pageRange(chunk.page_start, chunk.page_end)}</span>
                  </div>
                  <pre className="passage">{chunk.text}</pre>
                </div>
              ))}
              {chunks.length < chunkTotal ? (
                <button type="button" className="btn btn-small" onClick={onMoreChunks}>
                  Show more
                </button>
              ) : null}
            </div>
          </td>
        </tr>
      ) : null}
    </>
  );
}
