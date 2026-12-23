import type { Rate, Stage } from "./types";

export function pct(value: number | null | undefined): string {
  return value === null || value === undefined ? "–" : `${Math.round(value * 100)}%`;
}

export function rateText(rate: Rate): string {
  if (!rate.n || !rate.ci95) return "no tests";
  return `${pct(rate.rate)} (${rate.k}/${rate.n}; 95% CI ${pct(rate.ci95[0])}–${pct(rate.ci95[1])})`;
}

export const STAGE_LABEL: Record<Stage, string> = {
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

export function download(name: string, data: unknown) {
  const blob = new Blob([JSON.stringify(data, null, 2) + "\n"], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function caseFileName(key: string): string {
  return `${key.replaceAll("::", "__").replaceAll("/", "_")}.json`;
}

/** "1 document", "3 documents". */
export function count(n: number, noun: string): string {
  return `${n} ${noun}${n === 1 ? "" : "s"}`;
}

/** Save text (CSV, Markdown) as a file. */
export function downloadText(name: string, text: string, type = "text/plain") {
  const blob = new Blob([text], { type: `${type};charset=utf-8` });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
