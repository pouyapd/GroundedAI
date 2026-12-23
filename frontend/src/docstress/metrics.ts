/**
 * Every number the interface shows, derived from a DocStress report. Nothing here is estimated
 * or invented: each function counts test results, and the definitions are shown in the UI.
 */
import { STAGES, type Rate, type Report, type ResultRow, type Stage } from "./types";

export const EDIT_FAMILIES = [
  "value_change",
  "unit_restate",
  "boundary_shift",
  "structure_change",
  "superseded_edition",
  "question_paraphrase",
] as const;
export type EditFamily = (typeof EDIT_FAMILIES)[number];

/** Wilson score interval, as backend/docstress/stats.py computes it. */
export function wilson(k: number, n: number, z = 1.959963984540054): Rate {
  if (n === 0) return { k, n, rate: null, ci95: null };
  const p = k / n;
  const denom = 1 + (z * z) / n;
  const centre = (p + (z * z) / (2 * n)) / denom;
  const half = (z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n))) / denom;
  return { k, n, rate: p, ci95: [Math.max(0, centre - half), Math.min(1, centre + half)] };
}

export type TargetKind = "system" | "baseline" | "control" | "planted" | "external";

/** The kind of a target, from its name (the catalog says the same for built-in targets). */
export function targetKind(name: string): TargetKind {
  if (name === "grounded") return "system";
  if (name === "naive") return "baseline";
  if (name.startsWith("reference")) return "control";
  if (name.startsWith("planted")) return "planted";
  return "external";
}

/** Targets that stand for a real pipeline (not a control or a planted bug). */
export function isEvaluated(name: string): boolean {
  const kind = targetKind(name);
  return kind === "system" || kind === "baseline" || kind === "external";
}

export function resultsOf(report: Report, target: string): ResultRow[] {
  return report.results.filter((r) => r.target === target);
}

export interface StageSuccess {
  stage: Stage;
  passed: number;
  failed: number;
  hidden: number; // not exposed by the target
  notReached: number;
  rate: Rate; // passed / (passed + failed)
  latent: number; // failed although the test passed
}

export function stageSuccess(rows: ResultRow[]): StageSuccess[] {
  return STAGES.map((stage) => {
    let passed = 0;
    let failed = 0;
    let hidden = 0;
    let notReached = 0;
    let latent = 0;
    for (const row of rows) {
      const status = row.diagnosis.stages.find((s) => s.stage === stage)?.status;
      if (status === "pass") passed += 1;
      else if (status === "fail") {
        failed += 1;
        if (row.passed) latent += 1;
      } else if (status === "unobservable") hidden += 1;
      else notReached += 1;
    }
    return { stage, passed, failed, hidden, notReached, latent, rate: wilson(passed, passed + failed) };
  });
}

export interface TargetMetrics {
  target: string;
  tests: number;
  failures: number;
  pass: Rate;
  failureRate: Rate;
  /** Tests that passed on the original documents and still pass after the edit. */
  robustness: Rate;
  /** Tests that passed on the original documents and fail after the edit. */
  regressions: number;
  stages: StageSuccess[];
  failedAt: Record<Stage, number>;
  /** False when every test of the target reports the stage as unobservable: nothing was measured there. */
  exposed: Record<Stage, boolean>;
}

export function targetMetrics(report: Report, target: string): TargetMetrics {
  const rows = resultsOf(report, target);
  const failures = rows.filter((r) => !r.passed).length;
  const edited = rows.filter((r) => r.family !== "original" && r.baseline_passed === true);
  const kept = edited.filter((r) => r.passed).length;
  const failedAt = Object.fromEntries(STAGES.map((s) => [s, 0])) as Record<Stage, number>;
  for (const row of rows) if (!row.passed && row.diagnosis.failed_stage) failedAt[row.diagnosis.failed_stage] += 1;
  const stages = stageSuccess(rows);
  const exposed = Object.fromEntries(stages.map((s) => [s.stage, rows.length > 0 && s.hidden < rows.length])) as Record<Stage, boolean>;
  return {
    target,
    tests: rows.length,
    failures,
    pass: wilson(rows.length - failures, rows.length),
    failureRate: wilson(failures, rows.length),
    robustness: wilson(kept, edited.length),
    regressions: edited.length - kept,
    stages,
    failedAt,
    exposed,
  };
}

export interface FamilyStageCell {
  family: EditFamily;
  stage: Stage;
  failures: number; // failing tests whose failure starts at this stage
  tests: number; // tests of this family
  rate: number | null; // failures / tests
}

/** Rows: edit families; columns: the stage where each failure starts. */
export function familyStageMatrix(report: Report, targets: string[]): FamilyStageCell[] {
  const chosen = new Set(targets);
  const rows = report.results.filter((r) => chosen.has(r.target));
  const cells: FamilyStageCell[] = [];
  for (const family of EDIT_FAMILIES) {
    const ofFamily = rows.filter((r) => r.family === family);
    for (const stage of STAGES) {
      const failures = ofFamily.filter((r) => !r.passed && r.diagnosis.failed_stage === stage).length;
      cells.push({
        family,
        stage,
        failures,
        tests: ofFamily.length,
        rate: ofFamily.length ? failures / ofFamily.length : null,
      });
    }
  }
  return cells;
}

export interface FamilyPerformance {
  family: string;
  pass: Rate;
  flip: Rate;
}

export function familyPerformance(report: Report, target: string): FamilyPerformance[] {
  const rows = resultsOf(report, target);
  return ["original", ...EDIT_FAMILIES]
    .map((family) => {
      const ofFamily = rows.filter((r) => r.family === family);
      const base = ofFamily.filter((r) => r.baseline_passed === true && family !== "original");
      return {
        family,
        pass: wilson(ofFamily.filter((r) => r.passed).length, ofFamily.length),
        flip: wilson(base.filter((r) => !r.passed).length, base.length),
      };
    })
    .filter((f) => f.pass.n > 0);
}

export interface SeriesPoint {
  x: number;
  label: string;
  pass: Rate;
}

/**
 * Pass rate as more neutral text is inserted before the fact (boundary_shift, filler_N), with
 * the original documents as the 0-character point: the same questions under a growing edit.
 */
export function fillerSeries(report: Report, target: string): SeriesPoint[] {
  const rows = resultsOf(report, target);
  const facts = new Set(rows.filter((r) => r.setting.startsWith("filler_")).map((r) => r.fact));
  if (!facts.size) return [];
  const points: SeriesPoint[] = [];
  const original = rows.filter((r) => r.family === "original" && facts.has(r.fact));
  points.push({ x: 0, label: "Original", pass: wilson(original.filter((r) => r.passed).length, original.length) });
  const steps = [...new Set(rows.filter((r) => r.setting.startsWith("filler_")).map((r) => r.setting))]
    .map((s) => Number(s.slice("filler_".length)))
    .sort((a, b) => a - b);
  for (const step of steps) {
    const at = rows.filter((r) => r.setting === `filler_${step}`);
    points.push({ x: step, label: `+${step} chars`, pass: wilson(at.filter((r) => r.passed).length, at.length) });
  }
  return points;
}

export type Severity = "critical" | "high" | "medium" | "low";
export const SEVERITIES: Severity[] = ["critical", "high", "medium", "low"];

/**
 * A triage rule of this interface (how misleading the failure is to a reader), not part of the
 * DocStress verdict: an outdated figure stated as fact is worse than a refusal.
 */
export function severity(row: ResultRow): Severity | null {
  if (row.passed) return null;
  const { verdict, warned } = row.diagnosis;
  if (verdict === "stale") return "critical";
  if (verdict === "missing") return "high";
  if (verdict === "ambiguous") return warned ? "medium" : "high";
  if (verdict === "abstained") return "medium";
  return "low"; // a correct answer with a wrong citation
}

export const SEVERITY_TEXT: Record<Severity, string> = {
  critical: "States an outdated value as the answer",
  high: "Wrong, garbled or unflagged conflicting answer",
  medium: "Refused, or flagged the conflict between sources",
  low: "Correct value, wrong page cited",
};

export interface FailureRecord {
  id: string; // F-001, stable within a run
  row: ResultRow;
  severity: Severity;
}

/** The failing tests of a report, numbered in report order (deterministic). */
export function failuresOf(report: Report): FailureRecord[] {
  const out: FailureRecord[] = [];
  for (const row of report.results) {
    if (row.passed) continue;
    out.push({ id: `F-${String(out.length + 1).padStart(3, "0")}`, row, severity: severity(row) ?? "low" });
  }
  return out;
}

/** One line per target for history and comparisons. */
export interface RunSummary {
  target: string;
  tests: number;
  failures: number;
  regressions: number;
  passRate: number | null;
}

export function summarise(report: Report): RunSummary[] {
  return Object.keys(report.targets).map((target) => {
    const m = targetMetrics(report, target);
    return { target, tests: m.tests, failures: m.failures, regressions: m.regressions, passRate: m.pass.rate };
  });
}

/** Rank the targets that stand for real pipelines by pass rate (best first). */
export function rankTargets(report: Report): TargetMetrics[] {
  return Object.keys(report.targets)
    .filter(isEvaluated)
    .map((t) => targetMetrics(report, t))
    .sort((a, b) => (b.pass.rate ?? 0) - (a.pass.rate ?? 0));
}

/** Results as CSV (one line per test), for spreadsheets. */
export function resultsCsv(report: Report): string {
  const header = [
    "key",
    "target",
    "variant",
    "family",
    "setting",
    "fact",
    "question",
    "passed",
    "baseline_passed",
    "flipped",
    "verdict",
    "failed_stage",
    "attribution",
    "expected",
    "answer",
  ];
  const quote = (value: unknown) => {
    const text = value === null || value === undefined ? "" : String(value);
    return /[",\n\r]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
  };
  const lines = report.results.map((r) =>
    [
      r.key,
      r.target,
      r.variant,
      r.family,
      r.setting,
      r.fact,
      r.question_text,
      r.passed,
      r.baseline_passed,
      r.flipped,
      r.diagnosis.verdict,
      r.diagnosis.failed_stage,
      r.diagnosis.attribution,
      r.expectation.expected,
      r.observation.answer,
    ]
      .map(quote)
      .join(","),
  );
  return [header.join(","), ...lines].join("\n") + "\n";
}
