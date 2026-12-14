import type { ComparedDocument, EditionChange, EditionComparison } from "../api/types";
import { pageList } from "./format";

export const KIND_LABELS: Record<EditionChange["kind"], string> = {
  modified: "Changed",
  added: "Added",
  removed: "Removed",
  footnote_number: "Footnote numbers only",
  abbreviation: "Abbreviation only",
  numbering: "Section number only",
};

/** Kinds that rarely change the meaning: the server lists them apart, so the page does too. */
export const MINOR_KINDS: EditionChange["kind"][] = ["footnote_number", "abbreviation", "numbering"];

/** "MDCG 2019-11: Guidance ..." -> "mdcg 2019-11": what two editions of one document share. */
function designation(title: string): string | null {
  const match = /^((?:[A-Z][A-Za-z]{0,11} ){1,3}\d[\w./-]*)/.exec(title.trim());
  return match?.[1]?.toLowerCase() ?? null;
}

/** Two documents that look like editions of one document (the same designation at the start of
 * both titles), the one with a revision mark or the later year second. A suggestion only. */
export function suggestEditions<T extends { id: string; title: string }>(documents: T[]): [T, T] | null {
  const rank = (title: string): number => {
    const revision = /\brev(?:ision)?\.?\s*(\d+)/i.exec(title);
    const years = [...title.matchAll(/\b(?:19|20)\d\d\b(?![-/]\d)/g)].map((match) => Number(match[0]));
    return (revision ? Number(revision[1]) * 10_000 : 0) + (years.length > 0 ? Math.max(...years) : 0);
  };
  const groups = new Map<string, T[]>();
  for (const document of documents) {
    const key = designation(document.title);
    if (key) groups.set(key, [...(groups.get(key) ?? []), document]);
  }
  for (const group of groups.values()) {
    if (group.length < 2) continue;
    const ordered = [...group].sort((a, b) => rank(a.title) - rank(b.title));
    return [ordered[ordered.length - 2] as T, ordered[ordered.length - 1] as T];
  }
  return null;
}

const quote = (text: string) =>
  text
    .split("\n")
    .map((line) => `> ${line}`)
    .join("\n");

function describe(document: ComparedDocument): string {
  const unread = document.pages_without_text ?? [];
  const gap = unread.length > 0 ? `; NOT compared, no text: ${pageList(unread)}` : "";
  return `${document.title} (${document.filename}, ${document.pages} pages, SHA-256 ${document.sha256}${gap})`;
}

/** The comparison as Markdown, for a change assessment or a case file. */
export function comparisonMarkdown(result: EditionComparison, changes: EditionChange[], filter: string): string {
  const lines = [
    "# Comparison of two editions",
    "",
    `- Earlier: ${describe(result.old_document)}`,
    `- Later: ${describe(result.new_document)}`,
    `- Found: ${Object.entries(result.counts)
      .map(([kind, count]) => `${KIND_LABELS[kind as EditionChange["kind"]] ?? kind} ${count}`)
      .join(", ")}`,
    `- Listed here: ${changes.length} of ${result.changes.length} (${filter})`,
    "",
  ];
  changes.forEach((change, index) => {
    lines.push(`## ${index + 1}. ${KIND_LABELS[change.kind]}`, "");
    if (change.signals.length > 0) lines.push(`Check first: ${change.signals.join("; ")}`, "");
    if (change.old_text) lines.push(`Earlier, ${pageList(change.old_pages)}:`, "", quote(change.old_text), "");
    if (change.new_text) lines.push(`Later, ${pageList(change.new_pages)}:`, "", quote(change.new_text), "");
  });
  lines.push("---", "", `Method: ${result.method}`, "", ...result.limitations.map((item) => `- ${item}`), "");
  return lines.join("\n");
}

/** One row per change, for a spreadsheet. Cells that a spreadsheet would run as a formula are
 * written as text. */
export function comparisonCsv(changes: EditionChange[]): string {
  const cell = (value: string) => `"${(/^[=+\-@\t\r]/.test(value) ? `'${value}` : value).replaceAll('"', '""')}"`;
  const rows = [["No.", "Kind", "Check first", "Earlier pages", "Earlier text", "Later pages", "Later text", "Assessment"]];
  changes.forEach((change, index) =>
    rows.push([
      String(index + 1),
      KIND_LABELS[change.kind],
      change.signals.join("; "),
      change.old_pages.join(", "),
      change.old_text,
      change.new_pages.join(", "),
      change.new_text,
      "",
    ]),
  );
  // The byte order mark makes spreadsheet programs read the file as UTF-8.
  return `\uFEFF${rows.map((row) => row.map(cell).join(",")).join("\r\n")}\r\n`;
}
