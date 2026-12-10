import type { AnswerResponse, SourceOut } from "../api/types";

export interface QuotedLine {
  text: string;
  /** An item of a list in the document, shown as one. */
  item: boolean;
}

export interface QuotedStatement {
  source: SourceOut;
  page: number | null;
  lines: QuotedLine[];
}

const SENTENCE = /\s*([\s\S]*?)\s*\[(S\d+)\]([.!?]?)/gi;
const BULLET = /^(?:[•▪◦·*–-]|o(?=\s))\s+/;
const squash = (text: string) => text.replace(/\s+/g, " ").trim();

/** The page a quote stands on: that of the checked evidence holding it, else of the first evidence
 * from its passage, else where the passage starts. */
export function quotePage(response: AnswerResponse, label: string, text?: string): number | null {
  const evidence = (response.claims ?? [])
    .flatMap((claim) => claim.evidence)
    .filter((item) => item.label === label && item.page != null);
  const quote = text === undefined ? "" : squash(text);
  const holding = evidence.find((item) => {
    const known = squash(item.quote);
    return known.includes(quote) || quote.includes(known);
  });
  const passage = response.sources.find((source) => source.label === label);
  return holding?.page ?? evidence[0]?.page ?? passage?.page_start ?? null;
}

/**
 * A quote-only answer as the passages it quotes, in order: sentences that follow each other from
 * one page of one source belong together. Null when the answer is anything but sentences found
 * word for word in their sources; it is then shown as running text.
 */
export function quotedStatements(response: AnswerResponse): QuotedStatement[] | null {
  if (response.provider.is_llm || !response.answer) return null;
  const statements: QuotedStatement[] = [];
  let end = 0;
  for (const match of response.answer.matchAll(SENTENCE)) {
    if (match.index !== end) return null;
    end = match.index + match[0].length;
    const label = (match[2] ?? "").toUpperCase();
    const source = response.sources.find((item) => item.label === label);
    if (!source) return null;
    const passage = squash(source.text);
    const body = squash(match[1] ?? "");
    // The citation stands before the closing mark; a mark the document does not have is left out.
    const full = `${body}${match[3] ?? ""}`;
    const text = passage.includes(full) ? full : body;
    if (!body || !passage.includes(text)) return null;
    const page = quotePage(response, label, text);
    const line = { text: text.replace(BULLET, ""), item: BULLET.test(text) };
    const last = statements.at(-1);
    if (last && last.source.label === label && last.page === page) last.lines.push(line);
    else statements.push({ source, page, lines: [line] });
  }
  return statements.length > 0 && response.answer.slice(end).trim() === "" ? statements : null;
}
