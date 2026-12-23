import { targetKind, type Severity } from "./metrics";
import type { Stage } from "./types";

export const FAMILY_NAME: Record<string, string> = {
  original: "Original",
  value_change: "Value change",
  unit_restate: "Unit restatement",
  boundary_shift: "Boundary shift",
  structure_change: "Prose ↔ table",
  superseded_edition: "Stale edition",
  question_paraphrase: "Question paraphrase",
};

export const FAMILY_HINT: Record<string, string> = {
  original: "The documents as written",
  value_change: "One figure changes; the new one must be given",
  unit_restate: "The unit is written out (8.0 bar, 86 kilograms)",
  boundary_shift: "A page break or neutral text moves the fact",
  structure_change: "A sentence becomes a table row, or a row a sentence",
  superseded_edition: "An outdated edition is added next to the current one",
  question_paraphrase: "The same question in other words",
};

export function familyName(family: string): string {
  return FAMILY_NAME[family] ?? family;
}

export const SETTING_NAME: Record<string, string> = {
  original: "Original",
  value_change: "New value",
  page_split_before_value: "Break before value",
  page_split_after_value: "Break after value",
  filler_150: "+150 chars",
  filler_300: "+300 chars",
  filler_450: "+450 chars",
  filler_600: "+600 chars",
  unit_restate: "Unit restated",
  to_table: "Sentence → table",
  to_prose: "Table → sentence",
  structure_change: "Prose ↔ table",
  superseded_edition: "Old edition kept",
  paraphrase_1: "Paraphrase 1",
  paraphrase_2: "Paraphrase 2",
};

export function settingName(setting: string): string {
  return SETTING_NAME[setting] ?? setting;
}

export const STAGE_NAME: Record<Stage, string> = {
  extraction: "Extraction",
  retrieval: "Retrieval",
  answer: "Answer",
  citation: "Citation",
};

export const STAGE_LETTER: Record<Stage, string> = {
  extraction: "E",
  retrieval: "R",
  answer: "A",
  citation: "C",
};

export const STAGE_HINT: Record<Stage, string> = {
  extraction: "The fact's text is in what the target extracted from its page",
  retrieval: "The passages behind the answer contain the statement of the fact",
  answer: "The answer states the expected value and no outdated one",
  citation: "A cited page is the page that shows the value",
};

const TARGET_LABEL: Record<string, string> = {
  grounded: "GroundedAI (legacy)",
  naive: "Naive baseline",
  reference: "Reference control",
  "reference-blind": "Blind reference",
  "planted-extraction": "Planted: extraction",
  "planted-retrieval": "Planted: retrieval",
  "planted-stale": "Planted: stale",
  "planted-citation": "Planted: citation",
  http: "External HTTP",
};

export function targetLabel(name: string): string {
  return TARGET_LABEL[name] ?? name;
}

/**
 * Series colour of a target (CSS custom property). Fixed per target, never by rank, so a filter
 * never repaints the survivors. Controls and planted targets share a neutral ink.
 */
export function targetColor(name: string): string {
  if (name === "grounded") return "var(--series-grounded)";
  if (name === "naive") return "var(--series-naive)";
  if (targetKind(name) === "external") return "var(--series-external)";
  return "var(--series-neutral)";
}

export function stageColor(stage: Stage): string {
  return `var(--stage-${stage})`;
}

export const SEVERITY_NAME: Record<Severity, string> = {
  critical: "Critical",
  high: "High",
  medium: "Medium",
  low: "Low",
};
