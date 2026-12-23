import { useState, type ReactNode } from "react";

import type { Backend, ReplayResult } from "../backend";
import { STAGE_LABEL, caseFileName, count, download } from "../format";
import { caseFromReport, type Report, type StageStatus } from "../types";

const STATUS_TEXT: Record<StageStatus, string> = {
  pass: "Passed",
  fail: "Failed",
  unobservable: "Not exposed",
  not_reached: "Not reached",
};

const STATUS_ICON: Record<StageStatus, string> = {
  pass: "✓",
  fail: "✗",
  unobservable: "?",
  not_reached: "–",
};

function pattern(text: string): string {
  return text
    .trim()
    .split(/\s+/)
    .map((word) => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
    .join("\\s+");
}

/** Marks every occurrence of the given phrases (whitespace-insensitive). */
export function highlight(text: string, phrases: { text: string; className: string }[]): ReactNode[] {
  const usable = phrases.filter((p) => p.text.trim());
  if (!usable.length) return [text];
  const regex = new RegExp(usable.map((p) => `(${pattern(p.text)})`).join("|"), "g");
  const out: ReactNode[] = [];
  let last = 0;
  for (const match of text.matchAll(regex)) {
    const index = match.index ?? 0;
    if (index > last) out.push(text.slice(last, index));
    const group = match.slice(1).findIndex((g) => g !== undefined);
    out.push(
      <mark key={index} className={usable[group]?.className}>
        {match[0]}
      </mark>,
    );
    last = index + match[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

interface Props {
  report: Report;
  testKey: string;
  backend: Backend | null;
  onClose: () => void;
}

export function FailureView({ report, testKey, backend, onClose }: Props) {
  const row = report.results.find((r) => r.key === testKey);
  const [replayState, setReplayState] = useState<ReplayResult | "running" | null>(null);
  const [shrinkState, setShrinkState] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  if (!row) return null;
  const variant = report.variants.find((v) => v.id === row.variant);
  const { expectation, observation, diagnosis } = row;
  const location = expectation.location;
  const pages = report.pages[row.variant]?.[location.filename];
  const valuePhrases = [
    { text: expectation.expected, className: "ds-mark-expected" },
    ...expectation.forbidden.map((f) => ({ text: f, className: "ds-mark-forbidden" })),
  ];

  async function runReplay() {
    if (!backend) return;
    setError(null);
    setReplayState("running");
    try {
      setReplayState(await backend.replay(caseFromReport(report, row!.key)));
    } catch (e) {
      setReplayState(null);
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  async function runShrink() {
    if (!backend) return;
    setError(null);
    setShrinkState("Shrinking: removing documents and blocks while the failure stays the same…");
    try {
      const result = await backend.shrink(caseFromReport(report, row!.key));
      setShrinkState(
        `Reduced from ${count(result.documents[0], "document")} and ${count(result.blocks[0], "block")} ` +
          `to ${count(result.documents[1], "document")} and ${count(result.blocks[1], "block")}. ` +
          "The smaller case was downloaded.",
      );
      download(caseFileName(row!.key).replace(/\.json$/, ".min.json"), result.case);
    } catch (e) {
      setShrinkState(null);
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <section className="ds-failure" aria-labelledby="ds-failure-title">
      <header className="ds-failure-head">
        <div>
          <p className="ds-eyebrow">
            {row.target} · {variant?.description ?? row.variant}
          </p>
          <h2 id="ds-failure-title">{row.question_text}</h2>
        </div>
        <button type="button" className="ds-button ds-ghost" onClick={onClose}>
          Close
        </button>
      </header>

      <div className="ds-verdict-row">
        <div>
          <span className="ds-label">Expected</span>
          <strong>{expectation.expected}</strong>
          {expectation.forbidden.length > 0 && (
            <span className="ds-muted"> · must not say {expectation.forbidden.join(", ")}</span>
          )}
        </div>
        <div>
          <span className="ds-label">Verdict</span>
          <strong className={row.passed ? "ds-ok" : "ds-bad"}>
            {row.passed ? "Passed" : `Failed: ${diagnosis.verdict}`}
          </strong>
          {row.flipped && <span className="ds-pill">flip</span>}
          {diagnosis.warned && <span className="ds-pill">target warned: sources disagree</span>}
        </div>
      </div>

      <ol className="ds-pipeline" aria-label="Stages">
        {diagnosis.stages.map((s) => (
          <li
            key={s.stage}
            className={`ds-step ds-step-${s.status}${diagnosis.failed_stage === s.stage ? ` ds-step-first ds-stage-${s.stage}-edge` : ""}`}
          >
            <span className="ds-step-name">
              <span aria-hidden="true">{STATUS_ICON[s.status]}</span> {STAGE_LABEL[s.stage]}
            </span>
            <span className="ds-step-status">{STATUS_TEXT[s.status]}</span>
            {s.reason && <span className="ds-step-reason">{s.reason}</span>}
          </li>
        ))}
      </ol>
      {diagnosis.attribution === "upstream_unobservable" && (
        <p className="ds-note">
          An earlier stage is not exposed by this target, so the failure may have started there.
        </p>
      )}

      <h3>Answer</h3>
      <blockquote className="ds-answer">
        {observation.abstained || !observation.answer ? (
          <em>The target declined to answer{observation.detail.refusal ? ` (${String(observation.detail.refusal)})` : ""}.</em>
        ) : (
          highlight(observation.answer, valuePhrases)
        )}
      </blockquote>

      <div className="ds-columns">
        <div>
          <h3>
            The document <span className="ds-muted">{location.filename}</span>
          </h3>
          <p className="ds-muted">
            The fact is on page{location.pages.length > 1 ? "s" : ""} {location.pages.join(" and ")}; the value is on
            page {location.value_page}.
          </p>
          {pages ? (
            location.pages.map((page) => (
              <figure key={page} className="ds-page">
                <figcaption>Page {page}</figcaption>
                <pre>
                  {highlight(pages[page - 1] ?? "", [
                    ...location.fragments
                      .filter(([p]) => p === page)
                      .map(([, text]) => ({ text, className: "ds-mark-fact" })),
                  ])}
                </pre>
              </figure>
            ))
          ) : (
            <p className="ds-muted">Page text is not in this report.</p>
          )}
        </div>
        <div>
          <h3>What the target used</h3>
          {observation.passages === null ? (
            <p className="ds-muted">This target does not expose the passages it used.</p>
          ) : observation.passages.length === 0 ? (
            <p className="ds-muted">No passage was retrieved.</p>
          ) : (
            observation.passages.map((p, i) => (
              <figure key={i} className="ds-passage">
                <figcaption>
                  {p.filename} · page{p.pages.length > 1 ? "s" : ""} {p.pages.join(", ") || "?"}
                </figcaption>
                <p>{highlight(p.text, valuePhrases)}</p>
              </figure>
            ))
          )}
          <h3>Citations</h3>
          {observation.citations === null ? (
            <p className="ds-muted">This target does not expose citations.</p>
          ) : observation.citations.length === 0 ? (
            <p className="ds-muted">No page was cited.</p>
          ) : (
            <ul className="ds-citations">
              {observation.citations.map((c, i) => {
                const right = c.filename === location.filename && c.page === location.value_page;
                return (
                  <li key={i} className={right ? "ds-ok" : "ds-bad"}>
                    <span aria-hidden="true">{right ? "✓" : "✗"}</span> {c.filename} page {c.page}
                    <span className="ds-sr">{right ? " (shows the value)" : " (does not show the value)"}</span>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>

      <div className="ds-actions">
        <button
          type="button"
          className="ds-button"
          onClick={() => download(caseFileName(row.key), caseFromReport(report, row.key))}
        >
          Download reproducible case
        </button>
        {backend && (
          <>
            <button type="button" className="ds-button ds-secondary" onClick={runReplay} disabled={replayState === "running"}>
              {replayState === "running" ? "Replaying…" : "Replay now"}
            </button>
            {!row.passed && (
              <button type="button" className="ds-button ds-secondary" onClick={runShrink}>
                Shrink to a minimal case
              </button>
            )}
          </>
        )}
      </div>
      <p className="ds-muted ds-small">
        Replay from the command line: <code>docstress replay {caseFileName(row.key)}</code>
      </p>
      {replayState && replayState !== "running" && (
        <p role="status" className={replayState.reproduced ? "ds-ok" : "ds-bad"}>
          {replayState.reproduced
            ? "Reproduced: the PDFs are byte-identical and the diagnosis is the same."
            : `Not reproduced: ${replayState.differences.join("; ")}`}
        </p>
      )}
      {shrinkState && <p role="status">{shrinkState}</p>}
      {error && (
        <p role="alert" className="ds-bad">
          {error}
        </p>
      )}
    </section>
  );
}
