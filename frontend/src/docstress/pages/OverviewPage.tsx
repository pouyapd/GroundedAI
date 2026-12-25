import { ArrowRight, BarChart3, Bug, History, Play, X } from "lucide-react";
import { useMemo, useState } from "react";

import { StageStack, StageSuccessBars } from "../charts/Bars";
import { IntervalDots, LineChart } from "../charts/Lines";
import { pct } from "../format";
import { FAMILY_HINT, familyName, targetColor, targetLabel } from "../labels";
import { failuresOf, familyPerformance, isEvaluated, rankTargets, targetMetrics, wilson, type TargetMetrics } from "../metrics";
import { readFlag, writeFlag } from "../state/preferences";
import { href, navigate } from "../state/router";
import { useWorkspace } from "../state/workspace";
import type { Rate } from "../types";
import { Badge, Button, Card, EmptyState, Hint, Segmented, SkeletonCards } from "../ui/ui";
import { NoRun, PageHeader, SourceBadge, SyntheticBadge, formatWhen, plannedTests, quickRunFor, samePlan } from "./shared";

function Metric({ label, value, detail, hint, tone }: { label: string; value: string; detail?: string; hint: string; tone?: "good" | "bad" }) {
  return (
    <div className="ds-card ds-metric">
      <Hint text={hint}>
        <span className="ds-metric-label">{label}</span>
      </Hint>
      <span className={`ds-metric-value${tone ? ` ds-${tone}` : ""}`}>{value}</span>
      {detail && <span className="ds-metric-detail">{detail}</span>}
    </div>
  );
}

function rateDetail(rate: Rate): string {
  if (!rate.n || !rate.ci95) return "not measured";
  return `${rate.k} of ${rate.n} · 95% CI ${pct(rate.ci95[0])}–${pct(rate.ci95[1])}`;
}

export function OverviewPage() {
  const { activeRun, runs, runsLoading, backend, catalog, startRun, execution, setActiveRun, suiteId } = useWorkspace();
  const [welcome, setWelcome] = useState(() => !readFlag("docstress.welcomeDismissed"));
  const report = activeRun?.report ?? null;
  const evaluated = useMemo(() => (report ? Object.keys(report.targets).filter(isEvaluated) : []), [report]);
  const [focusChoice, setFocus] = useState<string | null>(null);
  const focus = focusChoice && evaluated.includes(focusChoice) ? focusChoice : (evaluated[0] ?? (report ? Object.keys(report.targets)[0] : null));
  const metrics = useMemo(() => (report && focus ? targetMetrics(report, focus) : null), [report, focus]);
  const allMetrics = useMemo(() => (report ? evaluated.map((t) => targetMetrics(report, t)) : []), [report, evaluated]);
  const ranked = useMemo(() => (report ? rankTargets(report) : []), [report]);
  const suite = catalog?.suites.find((s) => s.id === suiteId);
  const quick = quickRunFor(suite);
  const quickTests = plannedTests(suite, quick);
  const busy = execution.status === "running" || execution.status === "starting";

  const showcase = useMemo(() => {
    if (!report) return null;
    const failures = failuresOf(report).filter((f) => isEvaluated(f.row.target));
    const order = ["critical", "high", "medium", "low"];
    return [...failures].sort((a, b) => order.indexOf(a.severity) - order.indexOf(b.severity) || Number(b.row.flipped) - Number(a.row.flipped))[0] ?? null;
  }, [report]);

  // The runs of the suite on screen, like the run select in the top bar.
  const suiteRuns = useMemo(() => runs.filter((r) => r.report.suite.id === suiteId), [runs, suiteId]);
  // History: the dated runs (oldest first) that ran the same tests as the run shown, so rates are comparable.
  const history = useMemo(() => {
    const dated = runs
      .filter((r) => r.createdAt && report && samePlan(r.report, report))
      .sort((a, b) => (a.createdAt ?? "").localeCompare(b.createdAt ?? ""));
    const targets = [...new Set(dated.flatMap((r) => Object.keys(r.report.targets).filter(isEvaluated)))];
    return {
      labels: dated.map((r) => formatWhen(r.createdAt)),
      series: targets.map((target) => ({
        target,
        values: dated.map((r) => {
          if (!r.report.targets[target]) return null;
          const rows = r.report.results.filter((x) => x.target === target);
          return wilson(rows.filter((x) => x.passed).length, rows.length);
        }),
      })),
    };
  }, [runs, report]);

  function dismissWelcome() {
    writeFlag("docstress.welcomeDismissed", true);
    setWelcome(false);
  }

  async function quickRun() {
    navigate(["runs"]);
    await startRun(quick);
  }

  if (runsLoading && !report) {
    return (
      <>
        <PageHeader title="Overview" lead="Loading the sample run…" />
        <SkeletonCards count={8} />
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="Overview"
        lead="Where document question answering breaks: controlled edits to the documents, known answers, and every failure traced to the stage where it starts."
        meta={
          activeRun && (
            <>
              <SourceBadge run={activeRun} />
              <SyntheticBadge />
              <span className="ds-muted">
                {report?.suite.title} · {report?.results.length} tests
              </span>
            </>
          )
        }
      />

      {welcome && (
        <section className="ds-welcome" aria-labelledby="ds-welcome-title">
          <div className="ds-welcome-head">
            <div>
              <h2 id="ds-welcome-title">See how a document AI system fails, in two minutes</h2>
              <p>
                DocStress edits a document set in controlled ways (a page break inside a sentence, an outdated edition next to the
                current one, a sentence turned into a table) and checks every answer against the value it knows is right.
              </p>
            </div>
            <button type="button" className="ds-icon-btn" aria-label="Hide the introduction" onClick={dismissWelcome}>
              <X size={16} aria-hidden="true" />
            </button>
          </div>
          <ol className="ds-steps">
            <li className="ds-step-card">
              <span className="ds-step-num">1</span>
              <div>
                <strong>Explore the sample run</strong>
                <p>
                  {report
                    ? `${report.results.length} tests of ${Object.keys(report.targets).map(targetLabel).join(", ")} on ${report.suite.title}, measured with the same engine.`
                    : "Precomputed results of the built-in targets on this suite."}
                </p>
                <a className="ds-link" href={href(["analytics"])}>
                  Open the failure heatmap <ArrowRight size={14} aria-hidden="true" />
                </a>
              </div>
            </li>
            <li className="ds-step-card">
              <span className="ds-step-num">2</span>
              <div>
                <strong>Run a test yourself</strong>
                <p>
                  {backend
                    ? `${quickTests ?? "About 60"} tests on ${quick.facts?.length ?? 3} facts, page breaks and stale editions. ${backend.kind === "browser" ? "Runs in this page, nothing is uploaded." : "Runs on the local server."}`
                    : "Start `docstress ui` or open the browser build to run tests."}
                </p>
                <Button variant="primary" size="sm" icon={Play} onClick={quickRun} disabled={!backend || busy}>
                  {busy ? "A run is in progress" : "Run the quick test"}
                </Button>
              </div>
            </li>
            <li className="ds-step-card">
              <span className="ds-step-num">3</span>
              <div>
                <strong>Inspect a failure</strong>
                <p>
                  {showcase
                    ? `${targetLabel(showcase.row.target)}: “${showcase.row.question_text}” after ${familyName(showcase.row.family).toLowerCase()}.`
                    : "Open any failure to see each stage, the passages and the pages."}
                </p>
                {showcase && activeRun && (
                  <a className="ds-link" href={href(["failures", activeRun.id, showcase.id])}>
                    Open {showcase.id} <ArrowRight size={14} aria-hidden="true" />
                  </a>
                )}
              </div>
            </li>
          </ol>
        </section>
      )}

      {!report || !metrics ? (
        <NoRun />
      ) : (
        <>
          <div className="ds-toolbar" role="group" aria-label="Focus target">
            <span className="ds-toolbar-label">Metrics for</span>
            <Segmented
              label="Focus target"
              value={focus ?? ""}
              options={(evaluated.length ? evaluated : Object.keys(report.targets)).map((t) => ({
                value: t,
                label: (
                  <>
                    <span className="ds-dot" style={{ background: targetColor(t) }} aria-hidden="true" /> {targetLabel(t)}
                  </>
                ),
              }))}
              onChange={setFocus}
            />
          </div>

          <div className="ds-grid ds-grid-4">
            <Metric
              label="Test cases"
              value={String(metrics.tests)}
              detail={`${report.results.length} across ${Object.keys(report.targets).length} targets`}
              hint="Questions asked of this target: on the original documents and after every edit."
            />
            <Metric
              label="Robustness"
              value={pct(metrics.robustness.rate)}
              detail={rateDetail(metrics.robustness)}
              hint="Of the tests this target passed on the original documents, the share it still passes after the edit."
            />
            <Metric
              label="Failure rate"
              value={pct(metrics.failureRate.rate)}
              detail={rateDetail(metrics.failureRate)}
              hint="Failing tests among all tests of this target (wrong answer, or right answer with a wrong citation)."
            />
            <Metric
              label="Regressions"
              value={String(metrics.regressions)}
              detail={`flips out of ${metrics.robustness.n} tests correct before the edit`}
              hint="Tests that passed on the original documents and fail after the edit (flips)."
              tone={metrics.regressions ? "bad" : undefined}
            />
            {metrics.stages.map((s) => (
              <Metric
                key={s.stage}
                label={s.stage === "citation" ? "Citation accuracy" : `${s.stage[0]!.toUpperCase()}${s.stage.slice(1)} success`}
                value={s.passed + s.failed ? pct(s.rate.rate) : "not exposed"}
                detail={s.passed + s.failed ? rateDetail(s.rate) : `${s.hidden} tests: the target does not expose this stage`}
                hint={`Share of tests in which the ${s.stage} check passed, among tests where the target exposed it and it was reached.`}
              />
            ))}
          </div>

          <div className="ds-grid ds-grid-2">
            <Card title="Recent test runs" subtitle="Runs of this suite saved in this browser; the sample ships with the page" actions={<a className="ds-link" href={href(["runs"])}>All runs</a>}>
              {suiteRuns.length === 0 ? (
                <EmptyState icon={History} title="No runs yet" />
              ) : (
                <ul className="ds-list">
                  {suiteRuns.slice(0, 5).map((r) => {
                    const failures = r.report.results.filter((x) => !x.passed).length;
                    return (
                      <li key={r.id}>
                        <button type="button" className="ds-list-btn" aria-current={r.id === activeRun?.id ? "true" : undefined} onClick={() => setActiveRun(r.id)}>
                          <span className="ds-list-main">
                            <strong>{r.source === "sample" ? "Sample run" : r.label}</strong>
                            <span className="ds-muted">
                              {formatWhen(r.createdAt)} · {r.report.results.length} tests
                            </span>
                          </span>
                          <Badge tone={failures ? "bad" : "good"}>{failures} failures</Badge>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}
            </Card>
            <Card title="Best and weakest targets" subtitle="Real pipelines only (controls and planted bugs left out), by tests passed">
              {ranked.length === 0 ? (
                <p className="ds-muted">This run has no system or baseline target.</p>
              ) : (
                <ol className="ds-rank">
                  {ranked.map((m: TargetMetrics, i) => (
                    <li key={m.target}>
                      <span className="ds-rank-pos">{i === 0 ? "Best" : i === ranked.length - 1 ? "Weakest" : `#${i + 1}`}</span>
                      <span className="ds-rank-name">
                        <span className="ds-dot" style={{ background: targetColor(m.target) }} aria-hidden="true" />
                        {targetLabel(m.target)}
                      </span>
                      <span className="ds-rank-bar" aria-hidden="true">
                        <span style={{ width: `${(m.pass.rate ?? 0) * 100}%`, background: targetColor(m.target) }} />
                      </span>
                      <span className="ds-rank-value">
                        {pct(m.pass.rate)} <span className="ds-muted">({m.pass.k}/{m.pass.n})</span>
                      </span>
                    </li>
                  ))}
                </ol>
              )}
              {report.comparisons
                .filter((c) => isEvaluated(c.a) && isEvaluated(c.b))
                .map((c) => (
                  <p key={`${c.a}-${c.b}`} className="ds-note">
                    {targetLabel(c.a)} vs {targetLabel(c.b)}: exact McNemar p = {c.mcnemar_p < 0.001 ? c.mcnemar_p.toExponential(1) : c.mcnemar_p.toFixed(3)}
                    {c.mcnemar_p >= 0.05 ? " — this run does not separate them." : "."}
                  </p>
                ))}
            </Card>
          </div>

          <div className="ds-grid ds-grid-2">
            <Card title="Failure distribution" subtitle="Where each failure starts, per target" actions={<a className="ds-link" href={href(["analytics"])}><BarChart3 size={14} aria-hidden="true" /> Analytics</a>}>
              <StageStack metrics={allMetrics.length ? allMetrics : [metrics]} />
            </Card>
            <Card title="Pipeline stages" subtitle={`${targetLabel(metrics.target)}: share of tests in which each stage passed`}>
              <StageSuccessBars metrics={metrics} />
            </Card>
          </div>

          <Card title="Edit-family performance" subtitle="Tests passed per edit family, with 95% confidence intervals">
            <IntervalDots
              caption="Pass rate per edit family and target"
              targets={evaluated.length ? evaluated : [metrics.target]}
              rows={familyPerformance(report, metrics.target).map((f) => ({
                label: familyName(f.family),
                hint: FAMILY_HINT[f.family],
                values: Object.fromEntries(
                  (evaluated.length ? evaluated : [metrics.target]).map((t) => [
                    t,
                    familyPerformance(report, t).find((x) => x.family === f.family)?.pass ?? wilson(0, 0),
                  ]),
                ),
              }))}
            />
          </Card>

          <Card title="Test execution history" subtitle="Tests passed per run, for the runs saved in this browser that ran the same tests as this one">
            {history.labels.length < 2 ? (
              <EmptyState icon={History} title={history.labels.length ? "One run so far" : "No dated runs yet"}>
                <p>History appears after two dated runs with the same suite and tests. The sample run is precomputed and has no date.</p>
              </EmptyState>
            ) : (
              <LineChart xLabels={history.labels} series={history.series} caption="Tests passed per run" />
            )}
          </Card>

          {showcase && activeRun && (
            <Card title="Start with this failure" subtitle="The most severe failure of a real pipeline in this run">
              <a className="ds-feature-failure" href={href(["failures", activeRun.id, showcase.id])}>
                <Bug size={18} aria-hidden="true" />
                <span>
                  <strong>{showcase.id}</strong> · {targetLabel(showcase.row.target)} · {familyName(showcase.row.family)}
                  <span className="ds-block ds-muted">{showcase.row.question_text}</span>
                </span>
                <ArrowRight size={16} aria-hidden="true" />
              </a>
            </Card>
          )}
        </>
      )}
    </>
  );
}
