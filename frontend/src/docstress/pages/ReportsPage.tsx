import { Download, FileJson, FileSpreadsheet, FileUp, Printer, Repeat2 } from "lucide-react";
import { useMemo, useRef, useState, type ReactNode } from "react";

import { StageHeatmap } from "../charts/StageHeatmap";
import { caseFileName, count, download, downloadText, pct } from "../format";
import { STAGE_NAME, familyName, targetColor, targetLabel } from "../labels";
import {
  EDIT_FAMILIES,
  familyPerformance,
  familyStageMatrix,
  failuresOf,
  isEvaluated,
  rankTargets,
  resultsCsv,
  targetKind,
  targetMetrics,
  type TargetMetrics,
} from "../metrics";
import { href, navigate } from "../state/router";
import { useWorkspace, type RunEntry } from "../state/workspace";
import { STAGES, caseFromReport, type Rate, type Report, type Stage } from "../types";
import { Button, Card, EmptyState, Pagination, ScrollX } from "../ui/ui";
import { NoRun, PageHeader, SourceBadge, SyntheticBadge, formatDuration, formatWhen } from "./shared";

function ci(rate: Rate): string {
  return rate.ci95 ? `${pct(rate.ci95[0])}–${pct(rate.ci95[1])}` : "–";
}

function topStage(m: TargetMetrics): { stage: Stage; n: number } | null {
  let best: { stage: Stage; n: number } | null = null;
  for (const stage of STAGES) if (m.failedAt[stage] > (best?.n ?? 0)) best = { stage, n: m.failedAt[stage] };
  return best;
}

/** Plain sentences built from the report; every number is a count of test results. */
function executiveSummary(report: Report): string[] {
  const lines: string[] = [];
  for (const m of rankTargets(report)) {
    const family = familyPerformance(report, m.target)
      .filter((f) => f.family !== "original" && f.pass.n > 0)
      .sort((a, b) => (a.pass.rate ?? 0) - (b.pass.rate ?? 0))[0];
    const stage = topStage(m);
    lines.push(
      [
        `${targetLabel(m.target)} passed ${m.pass.k} of ${m.pass.n} tests (${pct(m.pass.rate)}, 95% CI ${ci(m.pass)}).`,
        m.robustness.n
          ? `Of the ${m.robustness.n} edited tests it got right on the original documents, ${m.regressions} failed after the edit.`
          : "",
        stage ? `Most failures start at ${STAGE_NAME[stage.stage].toLowerCase()} (${stage.n} of ${m.failures}).` : "",
        family && (family.pass.rate ?? 1) < 1
          ? `Weakest edit family: ${familyName(family.family).toLowerCase()} (${pct(family.pass.rate)} passed, ${family.pass.n} tests).`
          : "",
      ]
        .filter(Boolean)
        .join(" "),
    );
  }
  const controls = Object.keys(report.targets).filter((t) => targetKind(t) === "control");
  for (const t of controls) {
    const m = targetMetrics(report, t);
    lines.push(
      m.failures === 0
        ? `${targetLabel(t)} passed all ${m.tests} tests, so the tests are consistent with their ground truth.`
        : `Warning: ${targetLabel(t)} failed ${m.failures} tests. A failing control points to a broken test, not a broken target.`,
    );
  }
  const planted = Object.keys(report.targets).filter((t) => targetKind(t) === "planted");
  for (const t of planted) {
    const m = targetMetrics(report, t);
    const stage = topStage(m);
    lines.push(
      m.failures
        ? `${targetLabel(t)}: the planted bug was caught in ${m.failures} tests, most often at ${stage ? STAGE_NAME[stage.stage].toLowerCase() : "an unattributed stage"}.`
        : `${targetLabel(t)}: the planted bug was not caught in this run (its edit family may not be selected).`,
    );
  }
  return lines;
}

const PAGE = 10;

export function ReportsPage() {
  const ws = useWorkspace();
  const run = ws.activeRun;
  const fileInput = useRef<HTMLInputElement>(null);

  const actions = (
    <>
      <input
        ref={fileInput}
        type="file"
        accept="application/json,.json"
        hidden
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) void ws.openReportFile(file);
          event.target.value = "";
        }}
      />
      <Button icon={FileUp} onClick={() => fileInput.current?.click()}>
        Open report file
      </Button>
    </>
  );

  if (!run) {
    return (
      <>
        <PageHeader title="Reports" lead="A written report of one run, with exports." actions={actions} />
        <NoRun>
          <p>Run a test suite, or open a report JSON written by <code>docstress run</code>.</p>
        </NoRun>
      </>
    );
  }
  return <RunReport run={run} actions={actions} />;
}

function RunReport({ run, actions }: { run: RunEntry; actions: ReactNode }) {
  const report = run.report;
  const summary = useMemo(() => executiveSummary(report), [report]);
  const evaluated = useMemo(() => Object.keys(report.targets).filter(isEvaluated), [report]);
  const allTargets = useMemo(() => Object.keys(report.targets), [report]);
  const metrics = useMemo(() => allTargets.map((t) => targetMetrics(report, t)), [report, allTargets]);
  const heatTargets = evaluated.length ? evaluated : allTargets;
  const cells = useMemo(() => familyStageMatrix(report, heatTargets), [report, heatTargets]);
  const failures = useMemo(() => failuresOf(report), [report]);
  const flips = failures.filter((f) => f.row.flipped);
  const [page, setPage] = useState(1);
  const pages = Math.ceil(flips.length / PAGE);
  const shown = flips.slice((page - 1) * PAGE, page * PAGE);
  const suiteFacts = Object.keys(report.suite.facts).length;
  const facts = new Set(report.results.map((r) => r.fact)).size;
  const base = `docstress-${report.suite.id}-${run.id}`;

  return (
    <article className="ds-report">
      <PageHeader
        title="Reports"
        lead={`${report.suite.title}: ${run.label}`}
        meta={
          <>
            <SourceBadge run={run} />
            <SyntheticBadge />
            <span className="ds-muted">
              {[
                run.createdAt ? formatWhen(run.createdAt) : null,
                run.durationMs !== null ? formatDuration(run.durationMs) : null,
                `DocStress ${report.docstress}`,
              ]
                .filter(Boolean)
                .join(" · ")}
            </span>
          </>
        }
        actions={
          <div className="ds-row ds-gap-1 ds-no-print ds-wrap">
            {actions}
            <Button icon={FileJson} onClick={() => download(`${base}.json`, report)}>
              JSON
            </Button>
            <Button icon={FileSpreadsheet} onClick={() => downloadText(`${base}.csv`, resultsCsv(report), "text/csv")}>
              CSV
            </Button>
            <Button icon={Printer} onClick={() => window.print()} title="Opens the print dialog; choose “Save as PDF”">
              Print / PDF
            </Button>
          </div>
        }
      />

      <Card title="Executive summary" subtitle={`${count(report.results.length, "test")} on ${facts} of the ${suiteFacts} facts of a synthetic suite`}>
        <ul className="ds-summary-list">
          {summary.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
        {report.comparisons.length > 0 && (
          <>
            <h3 className="ds-h3">Paired comparisons</h3>
            <ul className="ds-summary-list">
              {report.comparisons.map((c) => (
                <li key={`${c.a}-${c.b}`}>
                  {targetLabel(c.a)} vs {targetLabel(c.b)} on {c.paired_tests} paired tests: only {targetLabel(c.a)} passed{" "}
                  {c.only_a_passed}, only {targetLabel(c.b)} passed {c.only_b_passed}; exact McNemar p ={" "}
                  {c.mcnemar_p < 0.001 ? c.mcnemar_p.toExponential(1) : c.mcnemar_p.toFixed(3)}
                  {c.mcnemar_p >= 0.05 ? " (this run does not separate them)." : "."}
                </li>
              ))}
            </ul>
          </>
        )}
      </Card>

      <Card title="Comparative metrics" subtitle="Rates with 95% Wilson intervals; failures counted at the stage where they start; – where a target does not expose a stage" pad={false}>
        <ScrollX label="Comparative metrics table">
          <table className="ds-table">
            <thead>
              <tr>
                <th scope="col">Target</th>
                <th scope="col" className="ds-num">Tests</th>
                <th scope="col" className="ds-num">Passed</th>
                <th scope="col">95% CI</th>
                <th scope="col" className="ds-num">Robustness</th>
                <th scope="col" className="ds-num">Flips</th>
                {STAGES.map((s) => (
                  <th key={s} scope="col" className="ds-num">
                    {STAGE_NAME[s]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {metrics.map((m) => (
                <tr key={m.target}>
                  <th scope="row">
                    <span className="ds-dot" style={{ background: targetColor(m.target) }} aria-hidden="true" /> {targetLabel(m.target)}
                  </th>
                  <td className="ds-num">{m.tests}</td>
                  <td className="ds-num">{pct(m.pass.rate)}</td>
                  <td>{ci(m.pass)}</td>
                  <td className="ds-num" title={`${m.robustness.k} of ${m.robustness.n}; 95% CI ${ci(m.robustness)}`}>
                    {pct(m.robustness.rate)}
                  </td>
                  <td className="ds-num">{m.regressions}</td>
                  {STAGES.map((s) => (
                    <td key={s} className="ds-num">
                      {m.exposed[s] ? (
                        m.failedAt[s]
                      ) : (
                        <span className="ds-muted" title="This target does not expose this stage">
                          –<span className="ds-sr-only"> not exposed</span>
                        </span>
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollX>
      </Card>

      <div className="ds-grid ds-grid-2">
        <Card title="Failure breakdown" subtitle={`${heatTargets.map(targetLabel).join(", ")}: click a cell to open its failures`}>
          <StageHeatmap
            cells={cells}
            measure="count"
            caption="Failures by edit family and starting stage"
            onOpen={(family, stage) => navigate(["failures"], { run: run.id, family, stage })}
          />
        </Card>
        <Card title="Pass rate per edit family" subtitle="With 95% Wilson intervals" pad={false}>
          <ScrollX label="Pass rate per edit family table">
            <table className="ds-table ds-table-compact">
              <thead>
                <tr>
                  <th scope="col">Edit family</th>
                  {heatTargets.map((t) => (
                    <th key={t} scope="col">
                      {targetLabel(t)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {["original", ...EDIT_FAMILIES].map((family) => (
                  <tr key={family}>
                    <th scope="row">{familyName(family)}</th>
                    {heatTargets.map((t) => {
                      const p = familyPerformance(report, t).find((f) => f.family === family)?.pass;
                      return (
                        <td key={t}>
                          {p && p.n ? (
                            <>
                              <strong>{pct(p.rate)}</strong> <span className="ds-muted">({p.k}/{p.n}; {ci(p)})</span>
                            </>
                          ) : (
                            <span className="ds-muted">not run</span>
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollX>
        </Card>
      </div>

      <Card
        title="Regressions"
        subtitle="Tests a target passed on the original documents and failed after the edit. Each is a reproducible case."
        pad={false}
      >
        {flips.length === 0 ? (
          <EmptyState icon={Repeat2} title="No regressions in this run" />
        ) : (
          <>
            <ScrollX label="Regressions table">
              <table className="ds-table">
                <thead>
                  <tr>
                    <th scope="col">ID</th>
                    <th scope="col">Target</th>
                    <th scope="col">Edit</th>
                    <th scope="col">Fact</th>
                    <th scope="col">Expected</th>
                    <th scope="col">Answer</th>
                    <th scope="col">Starts at</th>
                    <th scope="col" className="ds-no-print">
                      <span className="ds-sr-only">Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((f) => (
                    <tr key={f.row.key}>
                      <th scope="row">
                        <a className="ds-link ds-mono ds-nowrap" href={href(["failures", run.id, f.id])}>
                          {f.id}
                        </a>
                      </th>
                      <td>{targetLabel(f.row.target)}</td>
                      <td>{familyName(f.row.family)}</td>
                      <td>{report.suite.facts[f.row.fact]?.label ?? f.row.fact}</td>
                      <td className="ds-mono">{f.row.expectation.expected}</td>
                      <td className="ds-clip" title={f.row.observation.answer ?? ""}>
                        {f.row.observation.abstained ? <em>abstained</em> : (f.row.observation.answer ?? "–")}
                      </td>
                      <td>{f.row.diagnosis.failed_stage ? STAGE_NAME[f.row.diagnosis.failed_stage] : "–"}</td>
                      <td className="ds-no-print">
                        <Button
                          size="sm"
                          variant="ghost"
                          icon={Download}
                          aria-label={`Download case ${f.id}`}
                          onClick={() => download(caseFileName(f.row.key), caseFromReport(report, f.row.key))}
                        >
                          Case
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </ScrollX>
            {pages > 1 && (
              <div className="ds-card-foot ds-no-print">
                <Pagination
                  page={page}
                  pages={pages}
                  onPage={setPage}
                  total={flips.length}
                  from={(page - 1) * PAGE + 1}
                  to={Math.min(page * PAGE, flips.length)}
                />
              </div>
            )}
          </>
        )}
        <p className="ds-note ds-card-note">
          Replay a downloaded case with <code>docstress replay case.json</code>: it rebuilds byte-identical PDFs and checks
          the diagnosis is the same.
        </p>
      </Card>

      <div className="ds-grid ds-grid-2">
        <Card title="Methodology">
          <ul className="ds-summary-list">
            <li>
              Each test edits a document in a way whose correct answer is known by construction (metamorphic testing), so no
              human labels or model judges are needed.
            </li>
            <li>
              Documents are rendered to PDF deterministically; every case is identified by the SHA-256 of its PDFs and replays
              byte for byte.
            </li>
            <li>
              Every target gets a fresh, empty index for each edited variant. A failure is attributed to the first observable
              stage that failed: extraction, retrieval, answer or citation.
            </li>
            <li>
              A test passes when the answer is correct and the citation is right or not exposed. A flip is a test that passed
              on the original documents and fails after the edit.
            </li>
            <li>Rates carry 95% Wilson intervals; targets are compared on the same tests with an exact McNemar test.</li>
          </ul>
        </Card>
        <Card title="Limitations">
          <ul className="ds-summary-list">
            <li>
              The suite is synthetic and small ({count(suiteFacts, "fact")}; this run tested {facts}), so intervals are wide; results describe these documents
              and edits, not documents in general.
            </li>
            <li>
              Stages a target does not expose are reported as unobservable; their failures show up at a later stage with
              “upstream unobservable” attribution.
            </li>
            <li>
              Severity in this interface is a triage rule (an outdated value is worse than a refusal). It is not part of the
              DocStress verdict.
            </li>
            <li>The edit families test specific document changes; they do not measure answer quality in general.</li>
          </ul>
        </Card>
      </div>
    </article>
  );
}
