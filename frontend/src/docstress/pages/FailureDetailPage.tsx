import {
  ArrowLeft,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  CircleDashed,
  CircleSlash,
  Copy,
  Download,
  FileText,
  Minimize2,
  RefreshCw,
  XCircle,
} from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";

import { caseFileName, count, download } from "../format";
import { highlight } from "../highlight";
import { FAMILY_HINT, STAGE_HINT, STAGE_NAME, familyName, settingName, stageColor, targetColor, targetLabel } from "../labels";
import { failuresOf } from "../metrics";
import { href, navigate } from "../state/router";
import { useWorkspace } from "../state/workspace";
import { originalPassage, pageContaining, wordDiff } from "../sourceText";
import { caseFromReport, type StageStatus } from "../types";
import { Badge, Button, Card, EmptyState, IconButton, useScrollRegion } from "../ui/ui";
import { SeverityBadge, filteredFailures } from "./FailuresPage";
import { PageHeader, SourceBadge } from "./shared";

const STATUS: Record<StageStatus, { text: string; icon: ReactNode }> = {
  pass: { text: "Passed", icon: <CheckCircle2 size={16} aria-hidden="true" /> },
  fail: { text: "Failed", icon: <XCircle size={16} aria-hidden="true" /> },
  unobservable: { text: "Not exposed", icon: <CircleDashed size={16} aria-hidden="true" /> },
  not_reached: { text: "Not reached", icon: <CircleSlash size={16} aria-hidden="true" /> },
};

export function FailureDetailPage({ runId, failureId, params }: { runId: string; failureId: string; params: URLSearchParams }) {
  const ws = useWorkspace();
  const run = ws.getRun(runId);
  const records = useMemo(() => (run ? failuresOf(run.report) : []), [run]);
  const record = records.find((r) => r.id === failureId);
  const siblings = useMemo(() => filteredFailures(records, params), [records, params]);
  const position = siblings.findIndex((r) => r.id === failureId);
  const prev = position > 0 ? siblings[position - 1] : null;
  const next = position >= 0 && position < siblings.length - 1 ? siblings[position + 1] : null;
  const [pageTab, setPageTab] = useState<"modified" | "original">("modified");
  const [copied, setCopied] = useState(false);

  const listParams = Object.fromEntries(params);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.target instanceof HTMLElement && ["INPUT", "SELECT", "TEXTAREA"].includes(event.target.tagName)) return;
      if (event.key === "j" && next) navigate(["failures", runId, next.id], listParams);
      if (event.key === "k" && prev) navigate(["failures", runId, prev.id], listParams);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  });

  if (ws.runsLoading && !run) return <PageHeader title={failureId} lead="Loading…" />;
  if (!run || !record) {
    return (
      <>
        <PageHeader title="Failure not found" />
        <EmptyState icon={FileText} title={`No failure ${failureId} in this run`} action={<a className="ds-btn ds-btn-secondary ds-btn-md" href={href(["failures"])}>Back to the Failure Explorer</a>} />
      </>
    );
  }

  const { report } = run;
  const { row } = record;
  const { expectation, observation, diagnosis } = row;
  const location = expectation.location;
  const variant = report.variants.find((v) => v.id === row.variant);
  const original = originalPassage(report, row.fact);
  const modifiedPages = report.pages[row.variant]?.[location.filename];
  const originalPages = report.pages.original?.[original?.filename ?? location.filename];
  const originalPage = original ? pageContaining(originalPages, original.sentence) : null;
  const valuePhrases = [
    { text: expectation.expected, className: "ds-mark-expected" },
    ...expectation.forbidden.map((f) => ({ text: f, className: "ds-mark-forbidden" })),
  ];
  const key = `${run.id}::${row.key}`;
  const replay = ws.replays[key];
  const shrink = ws.shrinks[key];
  const cli = `docstress replay ${caseFileName(row.key)}`;
  const diff = original ? wordDiff(original.sentence, location.sentence) : [];
  const changed = diff.some((d) => d.kind !== "same");

  async function runShrink() {
    const result = await ws.shrink(run!.id, row.key);
    if (result) {
      download(caseFileName(row.key).replace(/\.json$/, ".min.json"), result.case);
      ws.notify({
        tone: "success",
        title: "Minimal case downloaded",
        body: `Reduced from ${count(result.documents[0], "document")} and ${count(result.blocks[0], "block")} to ${count(result.documents[1], "document")} and ${count(result.blocks[1], "block")}.`,
      });
    }
  }

  async function copyCli() {
    try {
      await navigator.clipboard.writeText(cli);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      ws.notify({ tone: "error", title: "Could not copy", body: "Select the command and copy it by hand." });
    }
  }

  return (
    <>
      <div className="ds-detail-nav">
        <a className="ds-link" href={href(["failures"], listParams)}>
          <ArrowLeft size={14} aria-hidden="true" /> All failures
        </a>
        <div className="ds-row ds-gap-1">
          <span className="ds-muted ds-small">{position >= 0 ? `${position + 1} of ${siblings.length}` : ""}</span>
          <IconButton icon={ChevronLeft} label="Previous failure (k)" disabled={!prev} onClick={() => prev && navigate(["failures", runId, prev.id], listParams)} />
          <IconButton icon={ChevronRight} label="Next failure (j)" disabled={!next} onClick={() => next && navigate(["failures", runId, next.id], listParams)} />
        </div>
      </div>

      <PageHeader
        title={`${record.id} · ${row.question_text}`}
        meta={
          <>
            <SeverityBadge severity={record.severity} />
            <Badge tone="neutral">
              <span className="ds-dot" style={{ background: targetColor(row.target) }} aria-hidden="true" /> {targetLabel(row.target)}
            </Badge>
            <Badge tone="neutral" title={FAMILY_HINT[row.family]}>
              {familyName(row.family)} · {settingName(row.setting)}
            </Badge>
            {row.flipped && <Badge tone="warn" title="Passed on the original documents, fails after this edit">Flip</Badge>}
            {diagnosis.warned && <Badge tone="info">Target warned: sources disagree</Badge>}
            <SourceBadge run={run} />
          </>
        }
        actions={
          <div className="ds-row ds-gap-1 ds-wrap">
            <Button icon={Download} onClick={() => download(caseFileName(row.key), caseFromReport(report, row.key))}>
              Download case
            </Button>
            {ws.backend && (
              <>
                <Button icon={RefreshCw} loading={replay === "running"} disabled={replay === "running"} onClick={() => ws.replay(run.id, row.key)}>
                  {replay === "running" ? "Replaying…" : "Replay"}
                </Button>
                <Button icon={Minimize2} loading={shrink === "running"} disabled={shrink === "running"} onClick={runShrink}>
                  {shrink === "running" ? "Shrinking…" : "Shrink"}
                </Button>
              </>
            )}
          </div>
        }
      />

      <div className="ds-grid ds-grid-2">
        <Card title="Expected and actual">
          <dl className="ds-compare">
            <div>
              <dt>Expected</dt>
              <dd>
                <strong className="ds-value ds-mark-expected">{expectation.expected}</strong>
                {expectation.forbidden.length > 0 && (
                  <span className="ds-muted">
                    {" "}
                    · must not state <span className="ds-mark-forbidden">{expectation.forbidden.join(", ")}</span>
                  </span>
                )}
              </dd>
            </div>
            <div>
              <dt>Actual answer</dt>
              <dd>
                <blockquote className="ds-answer">
                  {observation.abstained || !observation.answer ? (
                    <em>The target declined to answer{observation.detail.refusal ? ` (${String(observation.detail.refusal)})` : ""}.</em>
                  ) : (
                    highlight(observation.answer, valuePhrases)
                  )}
                </blockquote>
              </dd>
            </div>
            <div>
              <dt>Verdict</dt>
              <dd>
                <span className="ds-verdict ds-verdict-lg">{diagnosis.verdict}</span>
              </dd>
            </div>
            <div>
              <dt>Edit</dt>
              <dd>{variant?.description ?? row.variant}</dd>
            </div>
          </dl>
        </Card>

        <Card title="Where it failed" subtitle="Checked stage by stage against the known ground truth">
          <ol className="ds-pipeline">
            {diagnosis.stages.map((s) => {
              const first = diagnosis.failed_stage === s.stage;
              return (
                <li key={s.stage} className={`ds-pipe ds-pipe-${s.status}${first ? " ds-pipe-first" : ""}`} style={first ? { borderColor: stageColor(s.stage) } : undefined}>
                  <span className="ds-pipe-icon">{STATUS[s.status].icon}</span>
                  <div>
                    <span className="ds-pipe-name">
                      {STAGE_NAME[s.stage]} <span className="ds-muted">· {STATUS[s.status].text}</span>
                      {first && <Badge tone="bad">failure starts here</Badge>}
                    </span>
                    <span className="ds-pipe-reason">{s.reason || STAGE_HINT[s.stage]}</span>
                  </div>
                </li>
              );
            })}
          </ol>
          {diagnosis.attribution === "upstream_unobservable" && (
            <p className="ds-note">An earlier stage is not exposed by this target, so the failure may have started there.</p>
          )}
          {diagnosis.latent.length > 0 && <p className="ds-note">Latent failures (stage failed, answer right): {diagnosis.latent.map((s) => STAGE_NAME[s]).join(", ")}.</p>}
        </Card>
      </div>

      <Card title="Source passage" subtitle={`${location.filename} · the fact's text before and after the edit`}>
        <div className="ds-grid ds-grid-2 ds-grid-tight">
          <div>
            <h3 className="ds-h3">Original</h3>
            {original ? (
              <p className="ds-passage-text">{highlight(original.sentence, valuePhrases)}</p>
            ) : (
              <p className="ds-muted">The suite source is not in this report.</p>
            )}
          </div>
          <div>
            <h3 className="ds-h3">After the edit</h3>
            {original && changed ? (
              <p className="ds-passage-text ds-diff" aria-label={`Changed text: ${location.sentence}`}>
                {diff.map((part, i) =>
                  part.kind === "same" ? (
                    <span key={i}>{part.text}</span>
                  ) : part.kind === "added" ? (
                    <ins key={i}>{part.text}</ins>
                  ) : (
                    <del key={i}>{part.text}</del>
                  ),
                )}
              </p>
            ) : (
              <p className="ds-passage-text">{highlight(location.sentence, valuePhrases)}</p>
            )}
            {!changed && original && (
              <p className="ds-muted ds-small">
                The sentence itself is unchanged; the edit changed{" "}
                {row.family === "boundary_shift" ? "the layout around it" : row.family === "question_paraphrase" ? "only the question" : "the document set"}.
              </p>
            )}
          </div>
        </div>
      </Card>

      <Card
        title="Pages"
        subtitle={`Page text as rendered by DocStress (the PDFs are byte-identical on replay). The fact is on page${location.pages.length > 1 ? "s" : ""} ${location.pages.join(" and ")}; the value on page ${location.value_page}.`}
        actions={
          <div className="ds-segmented" role="group" aria-label="Page version">
            <button type="button" aria-pressed={pageTab === "modified"} onClick={() => setPageTab("modified")}>
              After the edit
            </button>
            <button type="button" aria-pressed={pageTab === "original"} onClick={() => setPageTab("original")}>
              Original
            </button>
          </div>
        }
      >
        {pageTab === "modified" ? (
          modifiedPages ? (
            <div className="ds-pages">
              {location.pages.map((page) => (
                <Paper key={page} caption={`${location.filename} · page ${page}`}>
                  {highlight(modifiedPages[page - 1] ?? "", location.fragments.filter(([p]) => p === page).map(([, text]) => ({ text, className: "ds-mark-fact" })))}
                </Paper>
              ))}
            </div>
          ) : (
            <p className="ds-muted">Page text is not in this report.</p>
          )
        ) : originalPages && originalPage ? (
          <div className="ds-pages">
            <Paper caption={`${original?.filename ?? ""} · page ${originalPage}`}>
              {highlight(originalPages[originalPage - 1] ?? "", original ? [{ text: original.sentence, className: "ds-mark-fact" }] : [])}
            </Paper>
          </div>
        ) : (
          <p className="ds-muted">The original page text is not in this report (reports written before this version keep it only when the original documents had failures).</p>
        )}
        {Object.keys(report.documents[row.variant] ?? {}).some((f) => f.includes("superseded")) && (
          <p className="ds-note">
            This variant also contains an outdated edition:{" "}
            {Object.keys(report.documents[row.variant] ?? {})
              .filter((f) => f.includes("superseded"))
              .join(", ")}
            .
          </p>
        )}
      </Card>

      <div className="ds-grid ds-grid-2">
        <Card title="Retrieval results" subtitle="The passages the answer was produced from">
          {observation.passages === null ? (
            <p className="ds-muted">This target does not expose the passages it used.</p>
          ) : observation.passages.length === 0 ? (
            <p className="ds-muted">No passage was retrieved.</p>
          ) : (
            <ol className="ds-passages">
              {observation.passages.map((p, i) => (
                <li key={i}>
                  <span className="ds-passage-meta">
                    #{i + 1} · {p.filename} · page{p.pages.length > 1 ? "s" : ""} {p.pages.join(", ") || "?"}
                    {p.filename !== location.filename && <Badge tone="outline">other document</Badge>}
                  </span>
                  <p>{highlight(p.text, valuePhrases)}</p>
                </li>
              ))}
            </ol>
          )}
        </Card>
        <div className="ds-stack">
          <Card title="Citations">
            {observation.citations === null ? (
              <p className="ds-muted">This target does not expose citations.</p>
            ) : observation.citations.length === 0 ? (
              <p className="ds-muted">No page was cited.</p>
            ) : (
              <ul className="ds-citations">
                {observation.citations.map((c, i) => {
                  const right = c.filename === location.filename && c.page === location.value_page;
                  return (
                    <li key={i} className={right ? "ds-good" : "ds-bad"}>
                      {right ? <CheckCircle2 size={14} aria-hidden="true" /> : <XCircle size={14} aria-hidden="true" />} {c.filename} · page {c.page}
                      <span className="ds-block ds-muted ds-small">{right ? "Shows the value." : `The value is on page ${location.value_page} of ${location.filename}.`}</span>
                    </li>
                  );
                })}
              </ul>
            )}
          </Card>
          <Card title="Reproducibility">
            <p>
              {replay && typeof replay === "object" && "reproduced" in replay ? (
                replay.reproduced ? (
                  <span className="ds-good">
                    <CheckCircle2 size={14} aria-hidden="true" /> Reproduced: the PDFs are byte-identical and the diagnosis is the same.
                  </span>
                ) : (
                  <span className="ds-bad">Not reproduced: {replay.differences.join("; ")}</span>
                )
              ) : replay && typeof replay === "object" && "error" in replay ? (
                <span className="ds-bad">Replay failed: {replay.error}</span>
              ) : replay === "running" ? (
                "Replaying…"
              ) : (
                <span className="ds-muted">Not replayed in this session.{ws.backend ? " Use Replay above." : " Download the case and replay it with the command below."}</span>
              )}
            </p>
            {shrink && typeof shrink === "object" && "case" in shrink && (
              <p className="ds-small">
                Shrunk to {count(shrink.documents[1], "document")} and {count(shrink.blocks[1], "block")} (from {shrink.documents[0]} and {shrink.blocks[0]}).
              </p>
            )}
            <div className="ds-code-row">
              <CodeLine text={cli} />
              <IconButton icon={Copy} label={copied ? "Copied" : "Copy command"} onClick={copyCli} />
            </div>
            <details className="ds-details">
              <summary>Document hashes (SHA-256)</summary>
              <ul className="ds-hashes">
                {Object.entries(report.documents[row.variant] ?? {}).map(([file, hash]) => (
                  <li key={file}>
                    <span>{file}</span>
                    <code>{hash.slice(0, 16)}…</code>
                  </li>
                ))}
              </ul>
            </details>
          </Card>
        </div>
      </div>
    </>
  );
}

/** One rendered page; it scrolls when its text is longer than the page box. */
function Paper({ caption, children }: { caption: string; children: ReactNode }) {
  const [ref, props] = useScrollRegion<HTMLElement>(`Page text: ${caption}`);
  return (
    <figure ref={ref} className="ds-paper" {...props}>
      <figcaption>{caption}</figcaption>
      <pre>{children}</pre>
    </figure>
  );
}

/** A command on one line; it scrolls sideways when it is longer than the box. */
function CodeLine({ text }: { text: string }) {
  const [ref, props] = useScrollRegion<HTMLElement>("Command");
  return (
    <code ref={ref} {...props}>
      {text}
    </code>
  );
}
