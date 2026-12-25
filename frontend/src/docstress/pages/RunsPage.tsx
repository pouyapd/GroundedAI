import { AlertTriangle, ArrowRight, Download, Play, RotateCcw, Square, Trash2, Zap } from "lucide-react";
import { useMemo, useState } from "react";

import type { RunRequest } from "../backend";
import { download, pct } from "../format";
import { FAMILY_HINT, familyName, targetColor, targetLabel } from "../labels";
import { EDIT_FAMILIES, isEvaluated } from "../metrics";
import { href, navigate } from "../state/router";
import { useWorkspace, type RunEntry } from "../state/workspace";
import { Badge, Button, Card, EmptyState, IconButton, ScrollX, useNow } from "../ui/ui";
import { PageHeader, SourceBadge, formatDuration, formatWhen, plannedTests, plannedVariants, quickRunFor } from "./shared";

const DEFAULT_TARGETS = ["grounded", "naive", "reference"];

export function RunsPage() {
  const ws = useWorkspace();
  const { backend, catalog, catalogState, execution, mode } = ws;
  const suite = catalog?.suites.find((s) => s.id === ws.suiteId) ?? catalog?.suites[0];
  // Start from the run in progress (or just finished) of this suite, so the form shows what is running.
  const current = execution.request?.suite === suite?.id ? execution.request : null;
  const [targets, setTargets] = useState<string[]>(() => current?.targets ?? DEFAULT_TARGETS);
  const [families, setFamilies] = useState<string[]>(() => current?.families ?? [...EDIT_FAMILIES]);
  const [facts, setFacts] = useState<string[]>(() => current?.facts ?? []);
  const busy = execution.status === "running" || execution.status === "starting";

  const usable = (catalog?.targets ?? []).filter((t) => t.name !== "http" || mode === "local");
  const httpUrl = ws.httpUrl;
  const request: RunRequest = {
    suite: suite?.id ?? "arden_hx200",
    targets,
    families,
    facts,
    ...(targets.includes("http") && httpUrl ? { http_url: httpUrl } : {}),
  };
  const variants = plannedVariants(suite, families, facts);
  const tests = plannedTests(suite, request);
  const problems = [
    !targets.length && "Choose at least one target.",
    !families.length && "Choose at least one edit family.",
    targets.includes("http") && !httpUrl && "Set the URL of your system on the AI Systems page.",
  ].filter(Boolean) as string[];

  function toggle(list: string[], value: string, set: (v: string[]) => void) {
    set(list.includes(value) ? list.filter((v) => v !== value) : [...list, value]);
  }

  function applyQuick() {
    const quick = quickRunFor(suite);
    setTargets(quick.targets);
    setFamilies(quick.families ?? []);
    setFacts(quick.facts ?? []);
  }

  function applyFull() {
    setTargets(DEFAULT_TARGETS);
    setFamilies([...EDIT_FAMILIES]);
    setFacts([]);
  }

  return (
    <>
      <PageHeader
        title="Test Runs"
        lead="Choose a suite, targets and edits, then run them with the DocStress engine. Progress, counts and results are measured as the run happens."
      />
      {!backend && (
        <Card>
          <EmptyState icon={AlertTriangle} title="No test runner in this view">
            <p>
              This page shows saved reports only. Start the local app with <code>docstress ui</code>, or open the browser build, to
              run tests.
            </p>
          </EmptyState>
        </Card>
      )}
      {backend && (
        <div className="ds-run-layout">
          <Card
            title="New run"
            subtitle={suite ? `${suite.title} · ${suite.documents.length} documents · ${suite.facts.length} facts` : catalogState === "loading" ? "Loading the catalog…" : "Catalog not available"}
            actions={
              <div className="ds-row ds-gap-1">
                <Button size="sm" icon={Zap} onClick={applyQuick} disabled={busy}>
                  Quick preset
                </Button>
                <Button size="sm" onClick={applyFull} disabled={busy}>
                  Full suite
                </Button>
              </div>
            }
          >
            <fieldset className="ds-fieldset" disabled={busy}>
              <legend>Targets</legend>
              <div className="ds-choice-grid">
                {usable.map((t) => (
                  <label key={t.name} className="ds-choice">
                    <input type="checkbox" checked={targets.includes(t.name)} onChange={() => toggle(targets, t.name, setTargets)} />
                    <span className="ds-choice-body">
                      <span className="ds-choice-title">
                        <span className="ds-dot" style={{ background: targetColor(t.name) }} aria-hidden="true" />
                        {t.label}
                        {t.kind !== "system" && t.kind !== "baseline" && <Badge tone="outline">{t.kind}</Badge>}
                      </span>
                      <span className="ds-choice-text">{t.description}</span>
                    </span>
                  </label>
                ))}
              </div>
              {mode === "browser" && <p className="ds-note">External HTTP systems run from the local app or the command line; the browser cannot open connections from Python.</p>}
            </fieldset>

            <fieldset className="ds-fieldset" disabled={busy}>
              <legend>Edit families</legend>
              <div className="ds-chip-row">
                {EDIT_FAMILIES.map((f) => (
                  <label key={f} className="ds-chip" title={FAMILY_HINT[f]}>
                    <input type="checkbox" checked={families.includes(f)} onChange={() => toggle(families, f, setFamilies)} />
                    <span>
                      {familyName(f)}
                      {suite && <span className="ds-chip-count">{plannedVariants(suite, [f], facts)}</span>}
                    </span>
                  </label>
                ))}
              </div>
            </fieldset>

            <fieldset className="ds-fieldset" disabled={busy}>
              <legend>
                Facts <span className="ds-muted">(none selected = all {suite?.facts.length ?? ""})</span>
              </legend>
              <div className="ds-chip-row">
                {(suite?.facts ?? []).map((f) => (
                  <label key={f.id} className="ds-chip">
                    <input type="checkbox" checked={facts.includes(f.id)} onChange={() => toggle(facts, f.id, setFacts)} />
                    <span>
                      {f.label} <span className="ds-muted">{f.value}</span>
                    </span>
                  </label>
                ))}
              </div>
            </fieldset>

            <div className="ds-run-summary">
              <div>
                <span className="ds-big">{tests ?? "–"}</span> tests
                <span className="ds-muted">
                  {" "}
                  · {variants ?? "–"} edited variants + the original · {targets.length} target{targets.length === 1 ? "" : "s"}
                </span>
                {problems.map((p) => (
                  <p key={p} className="ds-bad ds-small">
                    {p}
                  </p>
                ))}
              </div>
              <Button variant="primary" icon={Play} disabled={busy || problems.length > 0 || !suite} onClick={() => ws.startRun(request)}>
                {busy ? "Running…" : "Run tests"}
              </Button>
            </div>
          </Card>

          <LivePanel />
        </div>
      )}

      <RunHistory />
    </>
  );
}

function LivePanel() {
  const ws = useWorkspace();
  const { execution, runtimeStage, backend } = ws;
  const active = execution.status === "running" || execution.status === "starting";
  const now = useNow(active);
  const p = execution.progress;
  const elapsed = execution.startedAt ? ((execution.endedAt ?? now) - execution.startedAt) / 1000 : 0;
  const fraction = p && p.total ? p.done / p.total : 0;
  const eta = p && p.done > 1 && active ? (elapsed / p.done) * (p.total - p.done) : null;

  if (execution.status === "idle") {
    return (
      <Card title="Execution" subtitle="Nothing running">
        <EmptyState icon={Play} title="Ready">
          <p>
            {backend?.kind === "browser"
              ? "The first run downloads the Python runtime from the jsDelivr CDN (cached afterwards). A full run of the sample suite (402 tests) took about a minute on a laptop in testing."
              : "Runs execute on the local server; you can leave this page and come back."}
          </p>
        </EmptyState>
      </Card>
    );
  }

  return (
    <Card
      title="Execution"
      subtitle={
        execution.status === "starting"
          ? runtimeStage ?? "Starting the Python runtime…"
          : execution.status === "running"
            ? "Running with the DocStress engine"
            : execution.status === "finished"
              ? "Finished"
              : execution.status === "cancelled"
                ? "Stopped"
                : "Failed"
      }
      actions={
        active ? (
          <Button size="sm" variant="danger" icon={Square} onClick={() => ws.cancelRun()}>
            Stop
          </Button>
        ) : (
          <Button size="sm" variant="ghost" icon={RotateCcw} onClick={ws.resetExecution}>
            Clear
          </Button>
        )
      }
    >
      <div
        className="ds-progress"
        role="progressbar"
        aria-label="Run progress"
        aria-valuemin={0}
        aria-valuemax={p?.total ?? 0}
        aria-valuenow={p?.done ?? 0}
      >
        <span style={{ width: `${fraction * 100}%` }} className={execution.status === "failed" ? "ds-progress-bad" : undefined} />
      </div>
      <div className="ds-progress-meta">
        <span>
          {p ? (
            <>
              <strong>{p.done}</strong> of {p.total} variants
            </>
          ) : (
            "Preparing…"
          )}
        </span>
        <span className="ds-muted">
          {Math.round(elapsed)} s elapsed{eta !== null ? ` · about ${Math.max(1, Math.round(eta))} s left` : ""}
        </span>
      </div>

      {p && Object.keys(p.tally).length > 0 && (
        <table className="ds-table ds-table-compact">
          <thead>
            <tr>
              <th scope="col">Target</th>
              <th scope="col" className="ds-num">
                Tests done
              </th>
              <th scope="col" className="ds-num">
                Failed
              </th>
              <th scope="col" className="ds-num">
                Passed
              </th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(p.tally).map(([target, t]) => (
              <tr key={target}>
                <th scope="row">
                  <span className="ds-dot" style={{ background: targetColor(target) }} aria-hidden="true" /> {targetLabel(target)}
                </th>
                <td className="ds-num">{t.tests}</td>
                <td className={`ds-num${t.failed ? " ds-bad" : ""}`}>{t.failed}</td>
                <td className="ds-num">{t.tests ? pct((t.tests - t.failed) / t.tests) : "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {execution.log.length > 0 && (
        <div className="ds-log" aria-label="Completed variants">
          {execution.log
            .slice(-6)
            .reverse()
            .map((entry) => (
              <div key={`${entry.at}-${entry.variant}`} className="ds-log-line">
                <span className="ds-muted">{new Date(entry.at).toLocaleTimeString([], { minute: "2-digit", second: "2-digit" })}</span>
                <code>{entry.variant}</code>
              </div>
            ))}
        </div>
      )}

      {execution.status === "failed" && (
        <div className="ds-callout ds-callout-bad" role="alert">
          <AlertTriangle size={16} aria-hidden="true" />
          <div>
            <strong>The run failed.</strong>
            <p>{execution.error}</p>
            {execution.request && (
              <Button size="sm" icon={RotateCcw} onClick={() => ws.startRun(execution.request!)}>
                Try again
              </Button>
            )}
          </div>
        </div>
      )}
      {execution.status === "cancelled" && <p className="ds-note">The run was stopped; nothing was saved.</p>}
      {execution.status === "finished" && execution.runId && (
        <div className="ds-row ds-gap-1 ds-mt-2">
          <Button variant="primary" size="sm" icon={ArrowRight} onClick={() => navigate(["overview"])}>
            View results
          </Button>
          <a className="ds-btn ds-btn-secondary ds-btn-sm" href={href(["failures"], { run: execution.runId })}>
            Open failures
          </a>
        </div>
      )}
    </Card>
  );
}

function RunHistory() {
  const ws = useWorkspace();
  const [confirm, setConfirm] = useState<string | null>(null);
  const runs = ws.runs;
  const rows = useMemo(
    () =>
      runs.map((r: RunEntry) => {
        const evaluated = Object.keys(r.report.targets).filter(isEvaluated);
        const failures = r.report.results.filter((x) => !x.passed).length;
        // Names the row in the labels of its icon buttons, which otherwise repeat on every row.
        const name = r.source === "sample" ? `sample run of ${r.report.suite.title}` : r.label;
        return { r, evaluated, failures, name };
      }),
    [runs],
  );

  return (
    <Card title="Run history" subtitle={ws.storageAvailable ? "Saved in this browser (newest 10). Reports never leave this machine." : "This browser cannot save runs; they last for this session."} pad={false}>
      {rows.length === 0 ? (
        <EmptyState icon={Play} title="No runs yet" />
      ) : (
        <ScrollX label="Run history table">
          <table className="ds-table">
            <thead>
              <tr>
                <th scope="col">Run</th>
                <th scope="col">Suite</th>
                <th scope="col">Source</th>
                <th scope="col">When</th>
                <th scope="col">Targets</th>
                <th scope="col" className="ds-num">
                  Tests
                </th>
                <th scope="col" className="ds-num">
                  Failures
                </th>
                <th scope="col" className="ds-num">
                  Duration
                </th>
                <th scope="col">
                  <span className="ds-sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map(({ r, evaluated, failures, name }) => (
                <tr key={r.id} aria-current={ws.activeRun?.id === r.id ? "true" : undefined}>
                  <th scope="row">
                    <button type="button" className="ds-link-btn" onClick={() => ws.setActiveRun(r.id)}>
                      {r.source === "sample" ? "Sample run" : r.label}
                    </button>
                    {ws.activeRun?.id === r.id && <Badge tone="accent">shown</Badge>}
                  </th>
                  <td>{r.report.suite.title}</td>
                  <td>
                    <SourceBadge run={r} />
                  </td>
                  <td>{formatWhen(r.createdAt)}</td>
                  <td>
                    <span className="ds-target-dots">
                      {Object.keys(r.report.targets).map((t) => (
                        <span key={t} className="ds-dot" style={{ background: targetColor(t) }} title={targetLabel(t)} />
                      ))}
                    </span>
                    <span className="ds-muted ds-small"> {evaluated.map(targetLabel).join(", ") || "controls only"}</span>
                  </td>
                  <td className="ds-num">{r.report.results.length}</td>
                  <td className="ds-num">{failures}</td>
                  <td className="ds-num">{formatDuration(r.durationMs)}</td>
                  <td className="ds-actions-cell">
                    <a className="ds-icon-btn" href={href(["failures"], { run: r.id })} aria-label={`Open failures: ${name}`} title="Open failures">
                      <ArrowRight size={16} aria-hidden="true" />
                    </a>
                    <IconButton icon={Download} label={`Download report (JSON): ${name}`} title="Download report (JSON)" onClick={() => download(`docstress-report-${r.id}.json`, r.report)} />
                    {r.saved &&
                      (confirm === r.id ? (
                        <Button size="sm" variant="danger" onClick={() => ws.removeRun(r.id).then(() => setConfirm(null))}>
                          Delete
                        </Button>
                      ) : (
                        <IconButton icon={Trash2} label={`Delete saved run: ${name}`} title="Delete this saved run" onClick={() => setConfirm(r.id)} />
                      ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollX>
      )}
    </Card>
  );
}
