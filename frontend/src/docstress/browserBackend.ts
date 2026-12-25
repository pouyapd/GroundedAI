/** DocStress running in this browser, in a Web Worker (see worker.ts). */
import {
  RunCancelledError,
  checkHttpFromBrowser,
  type Backend,
  type HttpCheckResult,
  type Info,
  type OnProgress,
  type ReplayResult,
  type RunProgress,
  type RunRequest,
  type ShrinkResult,
} from "./backend";
import { isReport, type Report } from "./types";
import type { WorkerMessage, WorkerRequest } from "./worker";

type Pending = {
  resolve: (value: string | true) => void;
  reject: (error: Error) => void;
  progress?: OnProgress;
};

type Request = WorkerRequest extends infer R ? (R extends { id: number } ? Omit<R, "id"> : never) : never;

export class BrowserBackend implements Backend {
  readonly kind = "browser";
  readonly label = "Python in this browser";
  private worker: Worker | null = null;
  private next = 1;
  private pending = new Map<number, Pending>();
  private ready: Promise<void> | null = null;
  private listeners = new Set<(stage: string | null) => void>();
  private started = false;

  constructor(private readonly runtimeUrl: string) {}

  /** Runtime start-up messages ("Downloading the Python runtime", ...); null when ready. */
  onStage(listener: (stage: string | null) => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  get isStarted(): boolean {
    return this.started;
  }

  private emit(stage: string | null) {
    for (const listener of this.listeners) listener(stage);
  }

  private call(request: Request, progress?: OnProgress): Promise<string | true> {
    if (!this.worker) {
      this.worker = new Worker(new URL("./worker.ts", import.meta.url), { type: "module" });
      this.worker.onmessage = (event: MessageEvent<WorkerMessage>) => this.receive(event.data);
      this.worker.onerror = (event) => this.fail(new Error(event.message || "The Python runtime stopped"));
    }
    const id = this.next++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject, progress });
      this.worker?.postMessage({ ...request, id } as WorkerRequest);
    });
  }

  private fail(error: Error) {
    for (const pending of this.pending.values()) pending.reject(error);
    this.pending.clear();
  }

  private receive(message: WorkerMessage) {
    if (message.kind === "stage") {
      this.emit(message.stage);
      return;
    }
    const pending = this.pending.get(message.id);
    if (!pending) return;
    if (message.kind === "progress") {
      pending.progress?.(JSON.parse(message.state) as RunProgress);
      return;
    }
    this.pending.delete(message.id);
    if (message.kind === "result") pending.resolve(message.result);
    else pending.reject(new Error(message.error));
  }

  /** Download and start the Python runtime (the first call takes a few seconds). */
  start(): Promise<void> {
    this.ready ??= this.call({ kind: "init", runtimeUrl: this.runtimeUrl }).then(
      () => {
        this.started = true;
        this.emit(null);
      },
      (error: unknown) => {
        // The browser remembers a failed module download for the life of the worker, so a
        // retry (after the network is back) needs a new worker.
        this.worker?.terminate();
        this.worker = null;
        this.ready = null;
        this.emit(null);
        throw error;
      },
    );
    return this.ready;
  }

  private async text(request: Request, progress?: OnProgress): Promise<string> {
    await this.start();
    const result = await this.call(request, progress);
    if (typeof result !== "string") throw new Error("Unexpected reply from the Python runtime");
    return result;
  }

  async info(): Promise<Info> {
    return JSON.parse(await this.text({ kind: "info" })) as Info;
  }

  async run(request: RunRequest, progress: OnProgress): Promise<Report> {
    const report: unknown = JSON.parse(await this.text({ kind: "run", request: JSON.stringify(request) }, progress));
    if (!isReport(report)) throw new Error("The run did not produce a DocStress report");
    return report;
  }

  /** Python cannot be interrupted mid-run, so the worker is stopped; the next call restarts it. */
  async cancel(): Promise<void> {
    this.worker?.terminate();
    this.worker = null;
    this.ready = null;
    this.started = false;
    this.fail(new RunCancelledError());
    this.emit(null);
  }

  async replay(caseJson: Record<string, unknown>): Promise<ReplayResult> {
    return JSON.parse(await this.text({ kind: "replay", body: JSON.stringify(caseJson) })) as ReplayResult;
  }

  async shrink(caseJson: Record<string, unknown>): Promise<ShrinkResult> {
    return JSON.parse(await this.text({ kind: "shrink", body: JSON.stringify(caseJson) })) as ShrinkResult;
  }

  checkHttp(url: string): Promise<HttpCheckResult> {
    return checkHttpFromBrowser(url);
  }
}
