/**
 * Where DocStress runs: the local server (`docstress ui`), Python in this browser (Pyodide in a
 * Web Worker), or nowhere (viewer only: open a saved report).
 */
import { isReport, type Report } from "./types";

export interface SuiteBlock {
  kind: "heading" | "paragraph" | "table";
  text?: string;
  rows?: string[][];
}

export interface SuiteSource {
  id: string;
  title: string;
  description: string;
  facts: {
    id: string;
    document: string;
    label: string;
    value: { number: number; unit: string };
    alternative: { number: number; unit: string };
  }[];
  documents: { id: string; title: string; filename: string; blocks: SuiteBlock[] }[];
  questions: { id: string; fact: string; text: string; paraphrases?: string[] }[];
}

export interface SuiteInfo {
  id: string;
  title: string;
  description: string;
  dataset: string;
  documents: string[];
  facts: { id: string; label: string; value: string; document: string }[];
  questions: number;
  variants: Record<string, number>;
  variants_by_fact: Record<string, Record<string, number>>;
  source: SuiteSource;
}

export interface TargetInfo {
  name: string;
  label: string;
  description: string;
  kind: "system" | "baseline" | "control" | "planted" | "external";
  stages: string[];
  runs_in: ("cli" | "local" | "browser")[];
  detail: string;
}

export interface Info {
  version: string;
  families: string[];
  targets: TargetInfo[];
  suites: SuiteInfo[];
}

export interface RunRequest {
  suite: string;
  targets: string[];
  families?: string[];
  facts?: string[];
  http_url?: string;
}

export interface RunProgress {
  done: number;
  total: number;
  last: string | null;
  tally: Record<string, { tests: number; failed: number }>;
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

export interface HttpCheckResult {
  reachable: boolean;
  status: number | null;
  extracted: boolean;
  detail: string;
}

export type OnProgress = (progress: RunProgress) => void;

export class RunCancelledError extends Error {
  constructor() {
    super("The run was stopped.");
    this.name = "RunCancelledError";
  }
}

export interface Backend {
  readonly kind: "local" | "browser";
  readonly label: string;
  info(): Promise<Info>;
  run(request: RunRequest, progress: OnProgress): Promise<Report>;
  cancel(): Promise<void>;
  /** `allowUrl`: the URL of an HTTP case, shown to the user and confirmed before the call. */
  replay(caseJson: Record<string, unknown>, allowUrl?: string): Promise<ReplayResult>;
  shrink(caseJson: Record<string, unknown>, allowUrl?: string): Promise<ShrinkResult>;
  checkHttp(url: string): Promise<HttpCheckResult>;
}

async function json<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (body.detail) detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      // keep the status line
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

const allowQuery = (url?: string) => (url ? `?allow_url=${encodeURIComponent(url)}` : "");

/** The URL an HTTP case replays against, or null for built-in targets. */
export function caseHttpUrl(caseJson: Record<string, unknown>): string | null {
  const spec = (caseJson.target as { spec?: { name?: string; options?: { url?: unknown } } } | undefined)?.spec;
  return spec?.name === "http" && typeof spec.options?.url === "string" ? spec.options.url : null;
}

const post = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

interface RunStatus extends RunProgress {
  status: "running" | "finished" | "failed" | "cancelled";
  error: string | null;
}

/** The local server started by `docstress ui`. */
export class LocalBackend implements Backend {
  readonly kind = "local";
  readonly label = "Local server";
  private current: string | null = null;

  constructor(private readonly base = "") {}

  async info(): Promise<Info> {
    return json<Info>(await fetch(`${this.base}/api/info`));
  }

  async run(request: RunRequest, progress: OnProgress): Promise<Report> {
    const started = await json<{ id: string; total: number }>(await fetch(`${this.base}/api/runs`, post(request)));
    this.current = started.id;
    progress({ done: 0, total: started.total, last: null, tally: {} });
    try {
      for (;;) {
        await new Promise((resolve) => setTimeout(resolve, 400));
        const status = await json<RunStatus>(await fetch(`${this.base}/api/runs/${started.id}`));
        progress(status);
        if (status.status === "failed") throw new Error(status.error ?? "The run failed");
        if (status.status === "cancelled") throw new RunCancelledError();
        if (status.status === "finished") break;
      }
    } finally {
      this.current = null;
    }
    const report = await json<unknown>(await fetch(`${this.base}/api/runs/${started.id}/report`));
    if (!isReport(report)) throw new Error("The server returned something that is not a DocStress report");
    return report;
  }

  async cancel(): Promise<void> {
    if (this.current) await fetch(`${this.base}/api/runs/${this.current}/cancel`, { method: "POST" });
  }

  async replay(caseJson: Record<string, unknown>, allowUrl?: string): Promise<ReplayResult> {
    return json<ReplayResult>(await fetch(`${this.base}/api/replay${allowQuery(allowUrl)}`, post(caseJson)));
  }

  async shrink(caseJson: Record<string, unknown>, allowUrl?: string): Promise<ShrinkResult> {
    return json<ShrinkResult>(await fetch(`${this.base}/api/shrink${allowQuery(allowUrl)}`, post(caseJson)));
  }

  async checkHttp(url: string): Promise<HttpCheckResult> {
    return json<HttpCheckResult>(await fetch(`${this.base}/api/targets/http/check`, post({ url })));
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

/** The URL a user typed for the HTTP target, or an error message for them. */
export function checkTargetUrl(value: string): { url: string } | { error: string } {
  let parsed: URL;
  try {
    parsed = new URL(value.trim());
  } catch {
    return { error: "Enter a full URL that starts with http:// or https://" };
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    return { error: "Only http:// and https:// URLs are supported" };
  }
  if (parsed.username || parsed.password) {
    return { error: "Do not put credentials in the URL: DocStress sends no secrets." };
  }
  return { url: value.trim().replace(/\/+$/, "") };
}

/**
 * The same non-destructive check the local server makes (GET /extracted), from this page. The
 * target must allow requests from this origin (CORS); a blocked request cannot be told apart from
 * an unreachable host, and the message says so.
 */
export async function checkHttpFromBrowser(url: string): Promise<HttpCheckResult> {
  const checked = checkTargetUrl(url);
  if ("error" in checked) throw new Error(checked.error);
  try {
    const response = await fetch(`${checked.url}/extracted`, { headers: { Accept: "application/json" } });
    return {
      reachable: true,
      status: response.status,
      extracted: response.ok,
      detail: response.ok
        ? "The system answered and exposes extracted page text."
        : response.status === 404
          ? "The system answered; it does not expose extracted text."
          : `The system answered with HTTP ${response.status} on /extracted.`,
    };
  } catch {
    return {
      reachable: false,
      status: null,
      extracted: false,
      detail: "No answer: the system is not reachable from this page, or it does not allow requests from this origin (CORS).",
    };
  }
}

/** Reads a report the user picked or the sample shipped with the page. */
export async function readReport(source: File | string): Promise<Report> {
  let text: string;
  if (typeof source === "string") {
    const response = await fetch(source);
    if (!response.ok) throw new Error(`Could not load ${source} (${response.status})`);
    text = await response.text();
  } else {
    text = await source.text();
  }
  let data: unknown;
  try {
    data = JSON.parse(text);
  } catch {
    throw new Error("This file is not JSON.");
  }
  if (!isReport(data)) {
    const format = typeof data === "object" && data !== null ? (data as { format?: unknown }).format : undefined;
    if (format === "docstress-case/1")
      throw new Error("This is a DocStress case file, not a report. Replay it with: docstress replay <file>.");
    throw new Error("This file is not a DocStress report (docstress-report/1).");
  }
  return data;
}

/** The catalog written next to the browser demo (scripts/build_docstress_sample.py). */
export async function readCatalog(url: string): Promise<Info | null> {
  try {
    const response = await fetch(url);
    if (!response.ok) return null;
    return (await response.json()) as Info;
  } catch {
    return null;
  }
}
