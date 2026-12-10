export interface DiffPart {
  text: string;
  /** The words are only on this side. */
  changed: boolean;
}

const MAX_CELLS = 1_000_000;
// "10⁶", "5m²", "m³": the superscript is part of the value, not the mark of a footnote.
const POWER = /(?:(?:^|[^0-9.,])10|(?:^|[0-9(])[cdkmµμ]?m)[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+/;

/** Both texts as runs of shared and own words (longest common subsequence of words). White space
 * and footnote superscripts do not count as a difference; every character of both texts is kept. */
export function wordDiff(oldText: string, newText: string): { old: DiffPart[]; new: DiffPart[] } {
  const a = oldText.match(/\S+\s*/g) ?? [];
  const b = newText.match(/\S+\s*/g) ?? [];
  if (a.length * b.length > MAX_CELLS) {
    return { old: [{ text: oldText, changed: true }], new: [{ text: newText, changed: true }] };
  }
  const key = (word: string) => (POWER.test(word) ? word.trim() : word.trim().replace(/[⁰¹²³⁴⁵⁶⁷⁸⁹]+/g, ""));
  const ka = a.map(key);
  const kb = b.map(key);
  const width = b.length + 1;
  const length = new Uint32Array((a.length + 1) * width);
  const at = (i: number, j: number) => length[i * width + j] ?? 0;
  for (let i = a.length - 1; i >= 0; i -= 1) {
    for (let j = b.length - 1; j >= 0; j -= 1) {
      length[i * width + j] = ka[i] === kb[j] ? at(i + 1, j + 1) + 1 : Math.max(at(i + 1, j), at(i, j + 1));
    }
  }
  const left: DiffPart[] = [];
  const right: DiffPart[] = [];
  const push = (parts: DiffPart[], text: string, changed: boolean) => {
    const last = parts[parts.length - 1];
    if (last && last.changed === changed) last.text += text;
    else parts.push({ text, changed });
  };
  let i = 0;
  let j = 0;
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && ka[i] === kb[j]) {
      push(left, a[i] ?? "", false);
      push(right, b[j] ?? "", false);
      i += 1;
      j += 1;
    } else if (j >= b.length || (i < a.length && at(i + 1, j) >= at(i, j + 1))) {
      push(left, a[i] ?? "", true);
      i += 1;
    } else {
      push(right, b[j] ?? "", true);
      j += 1;
    }
  }
  return { old: left, new: right };
}
