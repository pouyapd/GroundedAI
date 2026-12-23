/** The DocStress report format (docstress-report/1), as written by backend/docstress/report.py. */

export const STAGES = ["extraction", "retrieval", "answer", "citation"] as const;
export type Stage = (typeof STAGES)[number];
export type StageStatus = "pass" | "fail" | "unobservable" | "not_reached";
export type Verdict = "correct" | "stale" | "ambiguous" | "missing" | "abstained";

export interface Rate {
  k: number;
  n: number;
  rate: number | null;
  ci95: [number, number] | null;
}

export interface Summary {
  tests: number;
  failures: number;
  pass: Rate;
  flip: Rate;
  failed_stage: Record<Stage, number>;
  unattributed: number;
  upstream_unobservable: number;
  verdicts: Partial<Record<Verdict, number>>;
  ambiguous_warned: number;
  latent: Partial<Record<Stage, number>>;
}

export interface TargetReport {
  spec: { name: string; options: Record<string, unknown> };
  describe: Record<string, unknown>;
  overall: Summary;
  by_family: Record<string, Summary>;
  by_setting: Record<string, Summary>;
}

export interface Passage {
  filename: string;
  pages: number[];
  text: string;
}

export interface Citation {
  filename: string;
  page: number;
}

export interface Observation {
  answer: string | null;
  abstained: boolean;
  passages: Passage[] | null;
  citations: Citation[] | null;
  detail: Record<string, unknown>;
  warned?: boolean | null;
}

export interface StageResult {
  stage: Stage;
  status: StageStatus;
  reason: string;
}

export interface Diagnosis {
  passed: boolean;
  failed_stage: Stage | null;
  attribution: "exact" | "upstream_unobservable" | null;
  latent: Stage[];
  verdict: Verdict;
  warned?: boolean | null;
  stages: StageResult[];
}

export interface Expectation {
  fact: string;
  expected: string;
  forbidden: string[];
  location: {
    filename: string;
    sentence: string;
    pages: number[];
    value_page: number;
    fragments: [number, string][];
  };
}

export interface ResultRow {
  key: string;
  target: string;
  variant: string;
  family: string;
  setting: string;
  fact: string;
  question: string;
  question_text: string;
  passed: boolean;
  baseline_passed: boolean | null;
  flipped: boolean;
  expectation: Expectation;
  observation: Observation;
  diagnosis: Diagnosis;
}

export interface VariantInfo {
  id: string;
  description: string;
  edits: { family: string; fact: string; params: Record<string, unknown> }[];
}

export interface Comparison {
  a: string;
  b: string;
  paired_tests: number;
  only_a_passed: number;
  only_b_passed: number;
  mcnemar_p: number;
}

export interface Report {
  format: "docstress-report/1";
  docstress: string;
  suite: {
    id: string;
    title: string;
    description: string;
    facts: Record<string, { label: string; document: string; value: string }>;
  };
  suite_source: unknown;
  variants: VariantInfo[];
  documents: Record<string, Record<string, string>>;
  pages: Record<string, Record<string, string[]>>;
  targets: Record<string, TargetReport>;
  comparisons: Comparison[];
  results: ResultRow[];
}

export function isReport(value: unknown): value is Report {
  return (
    typeof value === "object" &&
    value !== null &&
    (value as { format?: unknown }).format === "docstress-report/1" &&
    Array.isArray((value as { results?: unknown }).results)
  );
}

/** The case file of one test: the same object backend/docstress/report.py case_from_report
 * builds, so `docstress replay` accepts it. */
export function caseFromReport(report: Report, key: string): Record<string, unknown> {
  const result = report.results.find((r) => r.key === key);
  if (!result) throw new Error(`No test ${key} in this report`);
  const variant = report.variants.find((v) => v.id === result.variant);
  const target = report.targets[result.target];
  if (!variant || !target) throw new Error(`The report is missing data for ${key}`);
  return {
    format: "docstress-case/1",
    docstress: report.docstress,
    id: key,
    suite: report.suite_source,
    variant,
    question: { id: result.question, text: result.question_text },
    target: { spec: target.spec, describe: target.describe },
    documents: report.documents[result.variant],
    expectation: result.expectation,
    observation: result.observation,
    diagnosis: result.diagnosis,
    baseline_passed: result.baseline_passed,
  };
}

export const FAMILY_LABELS: Record<string, string> = {
  original: "Original",
  value_change: "Value change",
  boundary_shift: "Boundary shift",
  unit_restate: "Unit restated",
  structure_change: "Prose ↔ table",
  superseded_edition: "Superseded edition",
  question_paraphrase: "Paraphrased question",
};

/** Heatmap columns: every setting, in pipeline-meaningful order, with its family. */
export function settingColumns(report: Report): { setting: string; family: string; label: string }[] {
  const order = [
    "original",
    "value_change",
    "page_split_before_value",
    "page_split_after_value",
    "filler_150",
    "filler_300",
    "filler_450",
    "filler_600",
    "unit_restate",
    "structure_change",
    "superseded_edition",
    "paraphrase_1",
    "paraphrase_2",
  ];
  const labels: Record<string, string> = {
    original: "Original",
    value_change: "New value",
    page_split_before_value: "Break before value",
    page_split_after_value: "Break after value",
    filler_150: "+150 chars",
    filler_300: "+300 chars",
    filler_450: "+450 chars",
    filler_600: "+600 chars",
    unit_restate: "Unit restated",
    structure_change: "Prose ↔ table",
    superseded_edition: "Old edition kept",
    paraphrase_1: "Paraphrase 1",
    paraphrase_2: "Paraphrase 2",
  };
  const present = new Map<string, string>();
  for (const row of report.results) present.set(columnOf(row), row.family);
  const known = order.filter((s) => present.has(s));
  const extra = [...present.keys()].filter((s) => !order.includes(s)).sort();
  return [...known, ...extra].map((setting) => ({
    setting,
    family: present.get(setting) ?? "",
    label: labels[setting] ?? setting,
  }));
}

/** to_table and to_prose share one column: each fact has exactly one of them. */
export function columnOf(row: ResultRow): string {
  return row.family === "structure_change" ? "structure_change" : row.setting;
}
