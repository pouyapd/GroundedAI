/** The fact's passage in the original documents, rebuilt from the suite source in the report. */
import type { SuiteSource } from "./backend";
import type { Report } from "./types";

const PLACEHOLDER = /\{fact:([a-z0-9_]+)\}/g;

function fill(text: string, report: Report): string {
  return text.replace(PLACEHOLDER, (_, id: string) => report.suite.facts[id]?.value ?? `{${id}}`);
}

/** Sentences of a paragraph (the renderer's own text, so a simple split is enough). */
function sentences(text: string): string[] {
  return text.match(/[^.!?]+(?:[.!?]+|$)/g)?.map((s) => s.trim()).filter(Boolean) ?? [text];
}

export interface OriginalPassage {
  filename: string;
  sentence: string; // the fact's sentence (or table row) with every value filled in
  context: string; // the whole paragraph or table
  kind: "paragraph" | "table";
}

export function originalPassage(report: Report, factId: string): OriginalPassage | null {
  const source = report.suite_source as SuiteSource | undefined;
  if (!source?.documents) return null;
  const marker = `{fact:${factId}}`;
  for (const document of source.documents) {
    for (const block of document.blocks) {
      if (block.kind === "table" && block.rows) {
        const row = block.rows.find((cells) => cells.some((cell) => cell.includes(marker)));
        if (row) {
          return {
            filename: document.filename,
            sentence: fill(row.join("  "), report),
            context: block.rows.map((cells) => fill(cells.join("  "), report)).join("\n"),
            kind: "table",
          };
        }
      } else if (block.text?.includes(marker)) {
        const sentence = sentences(block.text).find((s) => s.includes(marker)) ?? block.text;
        return { filename: document.filename, sentence: fill(sentence, report), context: fill(block.text, report), kind: "paragraph" };
      }
    }
  }
  return null;
}

/** The page (1-based) of `pages` that contains most of the given text, or null. */
export function pageContaining(pages: string[] | undefined, text: string): number | null {
  if (!pages?.length) return null;
  const words = text.toLowerCase().split(/\s+/).filter((w) => w.length > 3);
  let bestPage: number | null = null;
  let bestScore = 0;
  for (let index = 0; index < pages.length; index++) {
    const flat = pages[index]!.toLowerCase().replace(/\s+/g, " ");
    const score = words.filter((w) => flat.includes(w)).length;
    if (score > bestScore) {
      bestScore = score;
      bestPage = index + 1;
    }
  }
  return bestPage;
}

export type DiffPart = { text: string; kind: "same" | "added" | "removed" };

/** Word-level diff (longest common subsequence); sentences are short, so O(n·m) is fine. */
export function wordDiff(before: string, after: string): DiffPart[] {
  const a = before.split(/(\s+)/).filter((t) => t.length);
  const b = after.split(/(\s+)/).filter((t) => t.length);
  const n = a.length;
  const m = b.length;
  const lcs: number[][] = Array.from({ length: n + 1 }, () => new Array<number>(m + 1).fill(0));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      lcs[i]![j] = a[i] === b[j] ? lcs[i + 1]![j + 1]! + 1 : Math.max(lcs[i + 1]![j]!, lcs[i]![j + 1]!);
    }
  }
  const parts: DiffPart[] = [];
  const push = (text: string, kind: DiffPart["kind"]) => {
    const last = parts.at(-1);
    if (last && last.kind === kind) last.text += text;
    else parts.push({ text, kind });
  };
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) {
      push(a[i]!, "same");
      i++;
      j++;
    } else if (lcs[i + 1]![j]! >= lcs[i]![j + 1]!) {
      push(a[i]!, "removed");
      i++;
    } else {
      push(b[j]!, "added");
      j++;
    }
  }
  while (i < n) push(a[i++]!, "removed");
  while (j < m) push(b[j++]!, "added");
  return parts;
}
