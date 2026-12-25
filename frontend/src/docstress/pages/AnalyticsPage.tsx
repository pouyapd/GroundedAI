import { Box, Grid3x3 } from "lucide-react";
import { Component, Suspense, lazy, useMemo, useState, type ReactNode } from "react";

import { MetricBars, StageStack, type MetricPanel } from "../charts/Bars";
import { IntervalDots, LineChart } from "../charts/Lines";
import { StageHeatmap } from "../charts/StageHeatmap";
import { FAMILY_HINT, familyName, targetColor, targetLabel } from "../labels";
import { EDIT_FAMILIES, familyPerformance, familyStageMatrix, fillerSeries, isEvaluated, targetMetrics, wilson } from "../metrics";
import { navigate } from "../state/router";
import { useWorkspace } from "../state/workspace";
import type { Stage } from "../types";
import { Card, EmptyState, Segmented, Skeleton } from "../ui/ui";
import { NoRun, PageHeader, SourceBadge, SyntheticBadge, formatWhen, samePlan } from "./shared";

const Landscape3D = lazy(() => import("../charts/Landscape3D"));

class ChartBoundary extends Component<{ fallback: ReactNode; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

const PANELS: MetricPanel[] = [
  {
    title: "Correct",
    hint: "tests passed",
    kind: "rate",
    value: (m) => ({ value: m.pass.rate, rate: m.pass, detail: `${m.pass.k} of ${m.pass.n} tests passed` }),
  },
  {
    title: "Flip rate",
    hint: "correct before, wrong after the edit",
    kind: "rate",
    lowerIsBetter: true,
    value: (m) => {
      const flip = wilson(m.regressions, m.robustness.n);
      return { value: flip.rate, rate: flip, detail: `${m.regressions} of ${m.robustness.n} tests correct before the edit` };
    },
  },
  ...(["extraction", "retrieval", "answer", "citation"] as Stage[]).map(
    (stage): MetricPanel => ({
      title: `${stage[0]!.toUpperCase()}${stage.slice(1)} failures`,
      hint: "failures that start at this stage",
      kind: "count",
      value: (m) =>
        m.exposed[stage]
          ? { value: m.failedAt[stage], detail: `${m.failedAt[stage]} of ${m.failures} failures start at ${stage}` }
          : { value: null, detail: `Not exposed: this target does not report its ${stage} stage, so nothing was measured there` },
    }),
  ),
];

export function AnalyticsPage() {
  const ws = useWorkspace();
  const run = ws.activeRun;
  const report = run?.report ?? null;
  const allTargets = useMemo(() => (report ? Object.keys(report.targets) : []), [report]);
  const defaults = useMemo(() => {
    const evaluated = allTargets.filter(isEvaluated);
    return evaluated.length ? evaluated : allTargets;
  }, [allTargets]);
  const [picked, setPicked] = useState<string[] | null>(null);
  const targets = (picked ?? defaults).filter((t) => allTargets.includes(t));
  const [measure, setMeasure] = useState<"count" | "rate">("count");
  // On a phone six edit-family names do not fit around a 3D floor: start with the 2D heatmap there.
  const [view3d, setView3d] = useState<"3d" | "2d">(() =>
    typeof window !== "undefined" && window.matchMedia?.("(max-width: 640px)").matches ? "2d" : "3d",
  );

  const cells = useMemo(() => (report ? familyStageMatrix(report, targets) : []), [report, targets]);
  const metrics = useMemo(() => (report ? targets.map((t) => targetMetrics(report, t)) : []), [report, targets]);
  const filler = useMemo(() => (report ? targets.map((t) => ({ target: t, points: fillerSeries(report, t) })) : []), [report, targets]);
  const fillerLabels = filler.find((f) => f.points.length)?.points.map((p) => p.label) ?? [];

  const history = useMemo(() => {
    // Only runs of the same tests as the run shown: a rate over another test plan is not comparable.
    const dated = ws.runs
      .filter((r) => r.createdAt && report && samePlan(r.report, report))
      .sort((a, b) => (a.createdAt ?? "").localeCompare(b.createdAt ?? ""));
    return {
      labels: dated.map((r) => formatWhen(r.createdAt)),
      series: targets.map((target) => ({
        target,
        values: dated.map((r) => {
          const rows = r.report.results.filter((x) => x.target === target);
          return rows.length ? wilson(rows.filter((x) => !x.passed).length, rows.length) : null;
        }),
      })),
    };
  }, [ws.runs, targets, report]);

  if (!report || !run) {
    return (
      <>
        <PageHeader title="Analytics" />
        <NoRun />
      </>
    );
  }

  function open(family: string, stage: Stage) {
    navigate(["failures"], { run: run!.id, family, stage, target: targets.length === 1 ? targets[0] : undefined });
  }

  const caption = `Failures of ${targets.map(targetLabel).join(", ")} by edit family and the stage where they start`;

  return (
    <>
      <PageHeader
        title="Analytics"
        lead="How each edit family breaks each pipeline stage, how targets compare, and how results move as an edit grows."
        meta={
          <>
            <SourceBadge run={run} />
            <SyntheticBadge />
          </>
        }
      />

      <div className="ds-filters" role="group" aria-label="Analytics filters">
        <fieldset className="ds-inline-fieldset">
          <legend>Targets</legend>
          {allTargets.map((t) => (
            <label key={t} className="ds-chip">
              <input
                type="checkbox"
                checked={targets.includes(t)}
                onChange={() => {
                  const next = targets.includes(t) ? targets.filter((x) => x !== t) : [...targets, t];
                  setPicked(next);
                }}
              />
              <span>
                <span className="ds-dot" style={{ background: targetColor(t) }} aria-hidden="true" /> {targetLabel(t)}
              </span>
            </label>
          ))}
        </fieldset>
        <Segmented
          label="Measure"
          value={measure}
          options={[
            { value: "count", label: "Failure count" },
            { value: "rate", label: "Failure rate" },
          ]}
          onChange={setMeasure}
        />
      </div>

      {targets.length === 0 ? (
        <Card>
          <EmptyState icon={Grid3x3} title="Choose at least one target" />
        </Card>
      ) : (
        <>
          <div className="ds-grid ds-grid-2-1">
            <Card title="Failure heatmap" subtitle="Rows: edit family · columns: the stage where each failure starts. Click a cell to inspect its failures.">
              <StageHeatmap cells={cells} measure={measure} onOpen={open} caption={caption} />
            </Card>
            <Card title="Where failures start" subtitle="Per target">
              <StageStack metrics={metrics} />
            </Card>
          </div>

          <Card
            title="Failure landscape"
            subtitle="X: edit family · Y: pipeline stage · Z: failures. The same data as the heatmap, to see where failures pile up."
            actions={
              <Segmented
                label="Landscape view"
                value={view3d}
                options={[
                  { value: "3d", label: <><Box size={14} aria-hidden="true" /> 3D</> },
                  { value: "2d", label: <><Grid3x3 size={14} aria-hidden="true" /> 2D</> },
                ]}
                onChange={setView3d}
              />
            }
          >
            {view3d === "2d" ? (
              <StageHeatmap cells={cells} measure={measure} onOpen={open} caption={caption} />
            ) : (
              <ChartBoundary fallback={<StageHeatmap cells={cells} measure={measure} onOpen={open} caption={caption} />}>
                <Suspense fallback={<Skeleton height={420} />}>
                  <Landscape3D cells={cells} measure={measure} onOpen={open} caption={caption} />
                </Suspense>
              </ChartBoundary>
            )}
          </Card>

          <Card title="Target comparison" subtitle="The same tests for every target; bars carry their values, faint bands the 95% interval">
            <MetricBars metrics={metrics} panels={PANELS} />
          </Card>

          <div className="ds-grid ds-grid-2">
            <Card title="Growing edit: neutral text before the fact" subtitle="Tests passed as 0 to 600 characters are inserted before the fact (boundary shift)">
              {fillerLabels.length > 1 ? (
                <LineChart
                  xLabels={fillerLabels}
                  series={filler.map((f) => ({ target: f.target, values: f.points.map((p) => p.pass) }))}
                  caption="Pass rate by inserted text"
                />
              ) : (
                <EmptyState icon={Grid3x3} title="No boundary-shift tests in this run" />
              )}
            </Card>
            <Card title="Edit families" subtitle="Tests passed per edit family and target, with 95% intervals">
              <IntervalDots
                caption="Pass rate per edit family"
                targets={targets}
                rows={["original", ...EDIT_FAMILIES].map((f) => ({
                  label: familyName(f),
                  hint: FAMILY_HINT[f],
                  values: Object.fromEntries(
                    targets.map((t) => [t, familyPerformance(report, t).find((p) => p.family === f)?.pass ?? wilson(0, 0)]),
                  ),
                }))}
              />
            </Card>
          </div>

          <Card title="Failure rate across runs" subtitle="Dated runs saved in this browser that ran the same suite and tests as this one">
            {history.labels.length < 2 ? (
              <EmptyState icon={Grid3x3} title="Needs two or more dated runs">
                <p>Run the same tests twice (for example after changing a target) to compare the runs here.</p>
              </EmptyState>
            ) : (
              <LineChart xLabels={history.labels} series={history.series} caption="Failure rate per run" yLabel="Tests failed" />
            )}
          </Card>
        </>
      )}
    </>
  );
}
