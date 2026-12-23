/**
 * Where DocStress runs: the local server (`docstress ui`), Python in this browser (Pyodide in a
 * Web Worker), or nowhere (viewer only: open a saved report).
 */
import { isReport, type Report } from "./types";

export interface SuiteInfo {
  id: string;
  title: string;
  description: string;
  documents: string[];
  facts: { id: string; label: string; value: string }[];
  questions: number;
}

export interface Info {
  version: string;
  families: string[];
  targets: { name: string; description: string }[];
  suites: SuiteInfo[];
}

export interface RunRequest {
  suite: string;
  targets: string[];
  families?: string[];
  facts?: string[];
}

export interface ReplayResult {
  reproduced: boolean;
  documents_identical: boolean;
  differences: string[];
}

export interface ShrinkResult {
  case: Record<string, unknown>;
  blocks: [number, number];
  documents: [number, number];
}

export type Progress = (done: number, total: number, last?: string) => void;

export interface Backend {
  readonly kind: "local" | "browser";
  readonly label: string;
  info(): Promise<Info>;
  run(request: RunRequest, progress: Progress): Promise<Report>;
  replay(caseJson: Record<string, unknown>): Promise<ReplayResult>;
  shrink(caseJson: Record<string, unknown>): Promise<ShrinkResult>;
}

async function json<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (body.detail) detail = String(body.detail);
    } catch {
      // keep the status line
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

const post = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

/** The local server started by `docstress ui`. */
export class LocalBackend implements Backend {
  readonly kind = "local";
  readonly label = "Local server";

  constructor(private readonly base = "") {}

  async info(): Promise<Info> {
    return json<Info>(await fetch(`${this.base}/api/info`));
  }

  async run(request: RunRequest, progress: Progress): Promise<Report> {
    const started = await json<{ id: string; total: number }>(
      await fetch(`${this.base}/api/runs`, post(request)),
    );
    progress(0, started.total);
    for (;;) {
      await new Promise((resolve) => setTimeout(resolve, 400));
      const status = await json<{ status: string; done: number; total: number; error: string | null; last: string | null }>(
        await fetch(`${this.base}/api/runs/${started.id}`),
      );
      progress(status.done, status.total, status.last ?? undefined);
      if (status.status === "failed") throw new Error(status.error ?? "The run failed");
      if (status.status === "finished") break;
    }
    const report = await json<unknown>(await fetch(`${this.base}/api/runs/${started.id}/report`));
    if (!isReport(report)) throw new Error("The server returned something that is not a DocStress report");
    return report;
  }

  async replay(caseJson: Record<string, unknown>): Promise<ReplayResult> {
    return json<ReplayResult>(await fetch(`${this.base}/api/replay`, post(caseJson)));
  }

  async shrink(caseJson: Record<string, unknown>): Promise<ShrinkResult> {
    return json<ShrinkResult>(await fetch(`${this.base}/api/shrink`, post(caseJson)));
  }
}

/** Is a local DocStress server answering at this origin? */
export async function detectLocal(base = ""): Promise<LocalBackend | null> {
  try {
    const response = await fetch(`${base}/api/info`, { headers: { Accept: "application/json" } });
    if (!response.ok || !(response.headers.get("content-type") ?? "").includes("json")) return null;
    return new LocalBackend(base);
  } catch {
    return null;
  }
}

/** Reads a report the user picked or the sample shipped with the page. */
export async function readReport(source: File | string): Promise<Report> {
  const text = typeof source === "string" ? await (await fetch(source)).text() : await source.text();
  let data: unknown;
  try {
    data = JSON.parse(text);
  } catch {
    throw new Error("This file is not JSON.");
  }
  if (!isReport(data)) throw new Error("This file is not a DocStress report (docstress-report/1).");
  return data;
}
