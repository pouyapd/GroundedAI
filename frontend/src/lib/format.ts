export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function formatMs(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "–";
  if (ms < 1) return "<1 ms";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(ms < 10_000 ? 2 : 1)} s`;
}

export function formatPercent(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined) return "–";
  return `${(value * 100).toFixed(digits)}%`;
}

export function formatScore(value: number | null | undefined, digits = 3): string {
  if (value === null || value === undefined) return "–";
  return value.toFixed(digits);
}

export function formatCompact(value: number): string {
  if (Math.abs(value) < 1000) return String(value);
  if (Math.abs(value) < 1_000_000) return `${(value / 1000).toFixed(value < 10_000 ? 1 : 0)}K`;
  return `${(value / 1_000_000).toFixed(1)}M`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "–";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function pageRange(start: number | null, end: number | null): string {
  if (start === null) return "";
  if (end === null || end === start) return `p. ${start}`;
  return `pp. ${start}–${end}`;
}

/** "page 4", "pages 2, 5-7": runs of consecutive pages collapsed; long lists end with "…". */
export function pageList(pages: number[], max = 12): string {
  const ordered = [...new Set(pages)].sort((a, b) => a - b);
  if (ordered.length === 0) return "";
  const runs: string[] = [];
  let start = ordered[0] as number;
  let previous = start;
  for (const page of [...ordered.slice(1), null]) {
    if (page !== null && page === previous + 1) {
      previous = page;
      continue;
    }
    runs.push(start === previous ? `${start}` : `${start}–${previous}`);
    if (page !== null) {
      start = page;
      previous = page;
    }
  }
  const label = ordered.length === 1 ? "page" : "pages";
  return runs.length > max ? `${label} ${runs.slice(0, max).join(", ")}, …` : `${label} ${runs.join(", ")}`;
}

export function formatDuration(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)} s`;
  if (seconds < 3600) return `${Math.round(seconds / 60)} min`;
  if (seconds < 86_400) return `${(seconds / 3600).toFixed(1)} h`;
  return `${(seconds / 86_400).toFixed(1)} d`;
}
