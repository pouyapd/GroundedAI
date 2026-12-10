import { useContext, useState } from "react";

import type { SourceOut } from "../api/types";
import { AppContext } from "../context";
import { formatScore, pageRange } from "../lib/format";
import { Badge } from "./Badge";

export function SourceCard({ source, highlighted }: { source: SourceOut; highlighted: boolean }) {
  const [expanded, setExpanded] = useState(false);
  const [openError, setOpenError] = useState<string | null>(null);
  const app = useContext(AppContext);
  const documentFile = app?.api.documentFile?.bind(app.api);
  const scores = source.scores;
  const openAtPage = async () => {
    if (!documentFile) return;
    setOpenError(null);
    try {
      const blob = await documentFile(source.document_id);
      const url = URL.createObjectURL(blob);
      const page = blob.type === "application/pdf" && source.page_start !== null ? `#page=${source.page_start}` : "";
      window.open(url + page, "_blank", "noopener");
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch {
      setOpenError("The original file could not be opened.");
    }
  };
  return (
    <article id={`source-${source.label}`} className={highlighted ? "source highlight" : "source"}>
      <div className="source-head">
        <span className="source-label">{source.label}</span>
        <span className="source-title">{source.document_title}</span>
        {source.page_start !== null ? (
          <span className="small muted">{pageRange(source.page_start, source.page_end)}</span>
        ) : null}
        {source.injection_flags.length > 0 ? (
          <Badge tone="warning">Contains instruction-like text</Badge>
        ) : null}
        {source.truncated ? <Badge tone="neutral">Shortened</Badge> : null}
        {source.ocr ? (
          <Badge
            tone="warning"
            title="Text recognised from a scanned page image, not extracted from a text layer. Check the quote against the page."
          >
            Read by OCR
          </Badge>
        ) : null}
      </div>
      <blockquote className="excerpt">{source.excerpt}</blockquote>
      {source.injection_flags.length > 0 ? (
        <p className="small muted" style={{ margin: "6px 0 0" }}>
          Detected patterns: {source.injection_flags.join(", ")}. The passage was given to the model as data only.
        </p>
      ) : null}
      <div className="source-actions">
        <button type="button" className="btn-link small" onClick={() => setExpanded((value) => !value)} aria-expanded={expanded}>
          {expanded ? "Hide full passage" : "Show full passage"}
        </button>
        {documentFile ? (
          <button type="button" className="btn-link small" onClick={() => void openAtPage()}>
            {source.page_start !== null ? `Open the document at p. ${source.page_start}` : "Open the document"}
          </button>
        ) : null}
      </div>
      {openError ? <p className="small error-text">{openError}</p> : null}
      <details className="scores-details">
        <summary className="small muted">Ranking details</summary>
        <div className="scores" aria-label="Retrieval scores">
          <span>lexical rank {scores.lexical_rank ?? "–"}</span>
          <span>dense rank {scores.dense_rank ?? "–"}</span>
          <span>fused {formatScore(scores.fused, 4)}</span>
          {scores.rerank !== null ? <span>rerank {formatScore(scores.rerank, 2)}</span> : null}
        </div>
      </details>
      {expanded ? <pre className="passage">{source.text}</pre> : null}
    </article>
  );
}
