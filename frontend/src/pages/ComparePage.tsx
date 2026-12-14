import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";

import type { ComparedDocument, DocumentOut, EditionChange, EditionComparison } from "../api/types";
import { Badge } from "../components/Badge";
import { Banner, EmptyState, Loading } from "../components/Banner";
import { ErrorBanner } from "../components/ErrorBanner";
import { useApp } from "../context";
import { comparisonCsv, comparisonMarkdown, KIND_LABELS, MINOR_KINDS, suggestEditions } from "../lib/comparisonReport";
import { download, openDocument } from "../lib/files";
import { pageList } from "../lib/format";
import { wordDiff, type DiffPart } from "../lib/wordDiff";

const FILTERS = [
  { id: "check", label: "Check first", title: "Changes of figures, units, limits, intervals, conditions, obligation words, negations, actors, classes or references" },
  { id: "all", label: "All changes", title: "Every added, removed and changed passage" },
  { id: "minor", label: "Numbering and abbreviations", title: "Only footnote numbers or a term written as its abbreviation" },
] as const;
type FilterId = (typeof FILTERS)[number]["id"];

const PAGE = 40;

function filtered(changes: EditionChange[], filter: FilterId): EditionChange[] {
  const minor = (change: EditionChange) => MINOR_KINDS.includes(change.kind);
  if (filter === "minor") return changes.filter(minor);
  if (filter === "check") return changes.filter((change) => !minor(change) && change.signals.length > 0);
  return changes.filter((change) => !minor(change));
}

/** What changed between two editions of a document, with both wordings and their pages. */
export function ComparePage({ active = true }: { active?: boolean }) {
  const { api } = useApp();
  const [documents, setDocuments] = useState<DocumentOut[] | null>(null);
  const [oldId, setOldId] = useState("");
  const [newId, setNewId] = useState("");
  const [suggested, setSuggested] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [result, setResult] = useState<EditionComparison | null>(null);
  const [filter, setFilter] = useState<FilterId>("check");
  const [shown, setShown] = useState(PAGE);
  const touched = useRef(false);

  // Again whenever the page is shown: documents are added on another tab.
  useEffect(() => {
    if (!active) return;
    let cancelled = false;
    api
      .listDocuments(0, 100)
      .then((page) => {
        if (cancelled) return;
        const ready = page.items.filter((doc) => doc.status === "ready");
        setDocuments(ready);
        const known = new Set(ready.map((doc) => doc.id));
        setOldId((id) => (known.has(id) ? id : ""));
        setNewId((id) => (known.has(id) ? id : ""));
        const pair = suggestEditions(ready);
        if (pair && !touched.current) {
          setOldId(pair[0].id);
          setNewId(pair[1].id);
          setSuggested(true);
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) setError(caught);
      });
    return () => {
      cancelled = true;
    };
  }, [api, active]);

  const changes = useMemo(() => (result ? filtered(result.changes, filter) : []), [result, filter]);

  function choose(side: "old" | "new", id: string) {
    touched.current = true;
    setSuggested(false);
    if (side === "old") setOldId(id);
    else setNewId(id);
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!api.compareEditions || !oldId || !newId || oldId === newId) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const found = await api.compareEditions(oldId, newId);
      setResult(found);
      setFilter(filtered(found.changes, "check").length > 0 ? "check" : "all");
      setShown(PAGE);
    } catch (caught) {
      setError(caught);
    } finally {
      setLoading(false);
    }
  }

  const filterLabel = FILTERS.find((item) => item.id === filter)?.label ?? filter;
  const same = oldId !== "" && oldId === newId;

  return (
    <>
      <div>
        <h1 className="page-title">Compare two editions</h1>
        <p className="page-intro">
          See what a revision added, removed or reworded, with the page in each edition. Changed figures, limits, conditions,
          obligation words, classes and references are pointed out. Whether a change matters for your device is your
          decision.
        </p>
      </div>

      {documents && documents.length < 2 ? (
        <div className="notice" role="status">
          <span>A comparison needs two ready documents: the earlier and the later edition.</span>
          <a className="btn btn-small btn-primary" href="#documents">
            Go to Documents
          </a>
        </div>
      ) : null}

      <form className="card" onSubmit={(event) => void onSubmit(event)} aria-label="Choose two editions">
        {!documents && !error ? <Loading label="Loading documents" /> : null}
        {documents ? (
          <div className="compare-form">
            {(
              [
                ["old", "Earlier edition", oldId],
                ["new", "Later edition", newId],
              ] as const
            ).map(([side, label, value]) => (
              <div className="field" key={side}>
                <label htmlFor={`edition-${side}`}>{label}</label>
                <select id={`edition-${side}`} value={value} onChange={(event) => choose(side, event.target.value)}>
                  <option value="">Choose a document</option>
                  {documents.map((doc) => (
                    <option key={doc.id} value={doc.id}>
                      {doc.title}
                    </option>
                  ))}
                </select>
              </div>
            ))}
            <div className="compare-actions">
              <button
                type="button"
                className="btn"
                disabled={!oldId && !newId}
                onClick={() => {
                  setOldId(newId);
                  setNewId(oldId);
                }}
              >
                Swap
              </button>
              <button type="submit" className="btn btn-primary" disabled={loading || !oldId || !newId || same}>
                {loading ? <span className="spinner" /> : null} Compare
              </button>
            </div>
          </div>
        ) : null}
        {same ? (
          <p role="alert" className="small error-text">
            Choose two different documents.
          </p>
        ) : suggested && !result ? (
          <p className="small muted" style={{ margin: "8px 0 0" }}>
            These two look like editions of the same document. Check the order before comparing.
          </p>
        ) : null}
      </form>

      {error ? <ErrorBanner error={error} /> : null}
      {loading ? <Loading label="Reading both documents and comparing them sentence by sentence" /> : null}

      {result ? (
        <>
          <Summary result={result} />
          <section className="card" aria-labelledby="changes-heading">
            <div className="card-header">
              <h2 id="changes-heading">Changes</h2>
              <div className="compare-actions">
                <button
                  type="button"
                  className="btn btn-small"
                  onClick={() => download("edition-changes.csv", comparisonCsv(changes), "text/csv;charset=utf-8")}
                >
                  Export list (CSV)
                </button>
                <button
                  type="button"
                  className="btn btn-small"
                  onClick={() =>
                    download("edition-changes.md", comparisonMarkdown(result, changes, filterLabel), "text/markdown;charset=utf-8")
                  }
                >
                  Export report (Markdown)
                </button>
              </div>
            </div>
            <div className="segmented" role="group" aria-label="Which changes to list">
              {FILTERS.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  aria-pressed={filter === item.id}
                  title={item.title}
                  onClick={() => {
                    setFilter(item.id);
                    setShown(PAGE);
                  }}
                >
                  {item.label} ({filtered(result.changes, item.id).length})
                </button>
              ))}
            </div>
            {changes.length === 0 ? (
              <EmptyState title="No changes of this kind">
                <p className="small">
                  {result.changes.length === 0
                    ? "The text of both editions is the same, apart from running headers, page numbers and cover dates."
                    : "Choose another list above."}
                </p>
              </EmptyState>
            ) : (
              <ol className="change-list">
                {changes.slice(0, shown).map((change, index) => (
                  <ChangeItem key={index} change={change} result={result} />
                ))}
              </ol>
            )}
            {changes.length > shown ? (
              <button type="button" className="btn" onClick={() => setShown(shown + PAGE)}>
                Show {Math.min(PAGE, changes.length - shown)} more of {changes.length}
              </button>
            ) : null}
            <details style={{ marginTop: 16 }}>
              <summary>How this comparison works, and its limits</summary>
              <p className="small secondary">{result.method}</p>
              <ul className="small secondary">
                {result.limitations.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </details>
          </section>
        </>
      ) : null}
    </>
  );
}

function unread(document: ComparedDocument): string | null {
  const pages = document.pages_without_text ?? [];
  return pages.length > 0 ? `${document.title}: ${pageList(pages)}` : null;
}

function Summary({ result }: { result: EditionComparison }) {
  const missing = [unread(result.old_document), unread(result.new_document)].filter((item) => item !== null);
  const total = result.unchanged_sentences + result.moved_sentences;
  return (
    <>
      {missing.length > 0 ? (
        <Banner tone="warning" title="Some pages have no text and were not compared">
          {missing.join(". ")}. They are scanned images, figures or blank pages. Check them by eye: a change there is not
          in the list.
        </Banner>
      ) : null}
      {result.truncated ? (
        <Banner tone="warning" title="The comparison reached its time limit">
          Some reworded sentences are listed as one removed and one added passage. No change is left out.
        </Banner>
      ) : null}
      <div className="stats" aria-label="Summary of the comparison">
        {(["modified", "added", "removed"] as const).map((kind) => (
          <div className="stat" key={kind}>
            <div className="stat-label">{KIND_LABELS[kind]}</div>
            <div className="stat-value">{result.counts[kind] ?? 0}</div>
          </div>
        ))}
        <div className="stat">
          <div className="stat-label">Unchanged sentences</div>
          <div className="stat-value">{total}</div>
          {result.moved_sentences > 0 ? <div className="stat-note">{result.moved_sentences} of them moved</div> : null}
        </div>
      </div>
    </>
  );
}

const KIND_TONE = { modified: "warning", added: "info", removed: "critical", footnote_number: "neutral", abbreviation: "neutral", numbering: "neutral" } as const;

function ChangeItem({ change, result }: { change: EditionChange; result: EditionComparison }) {
  const diff = useMemo(
    () =>
      change.old_text && change.new_text
        ? wordDiff(change.old_text, change.new_text)
        : {
            old: [{ text: change.old_text, changed: false }],
            new: [{ text: change.new_text, changed: false }],
          },
    [change],
  );
  return (
    <li className="change">
      <div className="claim-head">
        <Badge tone={KIND_TONE[change.kind]}>{KIND_LABELS[change.kind]}</Badge>
        {change.signals.map((signal) => (
          <span key={signal} className="signal">
            {signal.replace(" -> ", " → ")}
          </span>
        ))}
      </div>
      <div className="change-sides">
        <Side label="Earlier" document={result.old_document} pages={change.old_pages} parts={diff.old} mark="del" />
        <Side label="Later" document={result.new_document} pages={change.new_pages} parts={diff.new} mark="ins" />
      </div>
    </li>
  );
}

function Side({
  label,
  document,
  pages,
  parts,
  mark: Mark,
}: {
  label: string;
  document: ComparedDocument;
  pages: number[];
  parts: DiffPart[];
  mark: "del" | "ins";
}) {
  const { api } = useApp();
  const [failed, setFailed] = useState(false);
  const page = pages[0] ?? null;
  const empty = parts.every((part) => !part.text);
  return (
    <div className="change-side">
      <div className="small secondary change-place">
        <span>{label}</span>
        {!empty && page !== null ? (
          api.documentFile ? (
            <button
              type="button"
              className="btn-link small"
              onClick={() => {
                setFailed(false);
                openDocument(api, document.id, page).catch(() => setFailed(true));
              }}
              aria-label={`Open ${document.title} at page ${page}`}
            >
              {pageList(pages)}
            </button>
          ) : (
            <span>{pageList(pages)}</span>
          )
        ) : null}
      </div>
      {empty ? (
        <p className="small muted change-text">Not in this edition</p>
      ) : (
        <p className="change-text">
          {parts.map((part, index) => (part.changed ? <Mark key={index}>{part.text}</Mark> : <span key={index}>{part.text}</span>))}
        </p>
      )}
      {failed ? <p className="small error-text">The original file could not be opened.</p> : null}
    </div>
  );
}
