import type { ReactNode } from "react";

function pattern(text: string): string {
  return text
    .trim()
    .split(/\s+/)
    .map((word) => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
    .join("\\s+");
}

/** Marks every occurrence of the given phrases (whitespace-insensitive, so line breaks match). */
export function highlight(text: string, phrases: { text: string; className: string }[]): ReactNode[] {
  const usable = phrases.filter((p) => p.text.trim());
  if (!usable.length) return [text];
  const regex = new RegExp(usable.map((p) => `(${pattern(p.text)})`).join("|"), "g");
  const out: ReactNode[] = [];
  let last = 0;
  for (const match of text.matchAll(regex)) {
    const index = match.index ?? 0;
    if (index > last) out.push(text.slice(last, index));
    const group = match.slice(1).findIndex((g) => g !== undefined);
    out.push(
      <mark key={index} className={usable[group]?.className}>
        {match[0]}
      </mark>,
    );
    last = index + match[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}
