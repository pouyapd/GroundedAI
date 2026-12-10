import { useContext, useState } from "react";

import type { AnswerResponse, DocumentOut, SourceOut } from "../api/types";
import { AppContext } from "../context";
import {
  buildEvidenceRecord,
  DECISION_SUPPORT_NOTICE,
  evidenceRecordMarkdown,
  REVIEW_LABELS,
  type ReviewState,
  type SourceReview,
} from "../lib/evidenceRecord";
import { download } from "../lib/files";
import { quotePage } from "../lib/quotedAnswer";

const STATES = Object.keys(REVIEW_LABELS) as ReviewState[];

export interface EvidenceRecordInput {
  question: string;
  scope: string;
  /** Decisions made on this answer before (a reopened answer). */
  saved?: { reviews: Record<string, SourceReview>; reviewer: string };
  onReview?: (reviews: Record<string, SourceReview>, reviewer: string) => void;
}

/** Review each quoted passage and export the question, answer, quotes, pages, file hashes and
 * review decisions as one record. Nothing is stored on the server: the record is built here. */
export function EvidenceRecordPanel({
  question,
  scope,
  response,
  saved,
  onReview,
}: EvidenceRecordInput & { response: AnswerResponse }) {
  const app = useContext(AppContext);
  const [reviews, setReviews] = useState<Record<string, SourceReview>>(saved?.reviews ?? {});
  const [reviewer, setReviewerName] = useState(saved?.reviewer ?? "");
  const [message, setMessage] = useState<string | null>(null);

  const setReview = (label: string, change: Partial<SourceReview>) => {
    const next: Record<string, SourceReview> = {
      ...reviews,
      [label]: { state: "not_reviewed", note: "", ...reviews[label], ...change },
    };
    setReviews(next);
    onReview?.(next, reviewer);
  };
  const setReviewer = (name: string) => {
    setReviewerName(name);
    onReview?.(reviews, name);
  };

  const record = async () => {
    let documents: DocumentOut[];
    try {
      documents = app ? (await app.api.listDocuments(0, 100)).items : [];
    } catch {
      documents = []; // file names and hashes are left empty rather than blocking the export
    }
    return buildEvidenceRecord({
      question,
      scope,
      response,
      reviews,
      reviewer,
      documents,
      toolVersion: app?.status?.version ?? null,
    });
  };

  const copyMarkdown = async () => {
    const text = evidenceRecordMarkdown(await record());
    try {
      await navigator.clipboard.writeText(text);
      setMessage("Copied as Markdown.");
    } catch {
      download("evidence-record.md", text, "text/markdown");
      setMessage("The clipboard is not available here; the record was downloaded instead.");
    }
  };
  const downloadJson = async () => {
    download("evidence-record.json", JSON.stringify(await record(), null, 2), "application/json");
    setMessage("Downloaded as JSON.");
  };

  if (response.sources.length === 0) return null;
  const quoted = (source: SourceOut) => source.cited || (source.supports_claims?.length ?? 0) > 0;
  const used = response.sources.filter(quoted);
  const others = response.sources.filter((source) => !quoted(source));
  const reviewRow = (source: SourceOut) => {
    const review = reviews[source.label] ?? { state: "not_reviewed", note: "" };
    const page = quotePage(response, source.label);
    return (
      <li key={source.label}>
        <span className="source-label">{source.label}</span>{" "}
        <span className="small">
          {source.document_title}
          {page !== null ? `, p. ${page}` : ""}
        </span>
        <div className="review-controls">
          <label>
            <span className="sr-only">Review of {source.label}</span>
            <select
              value={review.state}
              onChange={(event) => setReview(source.label, { state: event.target.value as ReviewState })}
            >
              {STATES.map((state) => (
                <option key={state} value={state}>
                  {REVIEW_LABELS[state]}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span className="sr-only">Note on {source.label}</span>
            <input
              type="text"
              placeholder="Note (optional)"
              value={review.note}
              maxLength={500}
              onChange={(event) => setReview(source.label, { note: event.target.value })}
            />
          </label>
        </div>
      </li>
    );
  };
  return (
    <section className="evidence-record" aria-labelledby="evidence-record-heading">
      <h3 id="evidence-record-heading">Review and record the evidence</h3>
      <p className="small secondary">{DECISION_SUPPORT_NOTICE}</p>
      <ul className="review-list">{(used.length > 0 ? used : response.sources).map(reviewRow)}</ul>
      {used.length > 0 && others.length > 0 ? (
        <details open={others.some((source) => reviews[source.label])}>
          <summary>Other retrieved passages, not quoted ({others.length})</summary>
          <ul className="review-list">{others.map(reviewRow)}</ul>
        </details>
      ) : null}
      <div className="record-actions">
        <label>
          Reviewer{" "}
          <input type="text" value={reviewer} maxLength={100} onChange={(event) => setReviewer(event.target.value)} />
        </label>
        <button type="button" className="btn" onClick={() => void copyMarkdown()}>
          Copy record (Markdown)
        </button>
        <button type="button" className="btn" onClick={() => void downloadJson()}>
          Download record (JSON)
        </button>
      </div>
      {message ? (
        <p className="small secondary" role="status">
          {message}
        </p>
      ) : null}
    </section>
  );
}
