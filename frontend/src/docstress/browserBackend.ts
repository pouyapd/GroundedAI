/** DocStress running in this browser, in a Web Worker (see worker.ts). */
import type { Backend, Info, Progress, ReplayResult, RunRequest, ShrinkResult } from "./backend";
import { isReport, type Report } from "./types";
import type { WorkerMessage, WorkerRequest } from "./worker";

type Pending = {
  resolve: (value: string | true) => void;
  reject: (error: Error) => void;
  progress?: Progress;
};

type Request = WorkerRequest extends infer R ? (R extends { id: number } ? Omit<R, "id"> : never) : never;

export class BrowserBackend implements Backend {
  readonly kind = "browser";
  readonly label = "Python in this browser";
  private worker: Worker | null = null;
  private next = 1;
  private pending = new Map<number, Pending>();
  private ready: Promise<void> | null = null;

  constructor(
    private readonly runtimeUrl: string,
    private readonly onStage: (stage: string) => void = () => undefined,
  ) {}

  private call(request: Request, progress?: Progress): Promise<string | true> {
    if (!this.worker) {
      this.worker = new Worker(new URL("./worker.ts", import.meta.url), { type: "module" });
      this.worker.onmessage = (event: MessageEvent<WorkerMessage>) => this.receive(event.data);
    }
    const id = this.next++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject, progress });
      this.worker?.postMessage({ ...request, id } as WorkerRequest);
    });
  }

  private receive(message: WorkerMessage) {
    if (message.kind === "stage") {
      this.onStage(message.stage);
      return;
    }
    const pending = this.pending.get(message.id);
    if (!pending) return;
    if (message.kind === "progress") {
      pending.progress?.(message.done, message.total, message.last);
      return;
    }
    this.pending.delete(message.id);
    if (message.kind === "result") pending.resolve(message.result);
    else pending.reject(new Error(message.error));
  }

  private start(): Promise<void> {
    this.ready ??= this.call({ kind: "init", runtimeUrl: this.runtimeUrl }).then(
      () => undefined,
      (error: unknown) => {
        this.ready = null;
        throw error;
      },
    );
    return this.ready;
  }

  private async text(request: Request, progress?: Progress): Promise<string> {
    await this.start();
    const result = await this.call(request, progress);
    if (typeof result !== "string") throw new Error("Unexpected reply from the Python runtime");
    return result;
  }

  async info(): Promise<Info> {
    return JSON.parse(await this.text({ kind: "info" })) as Info;
  }

  async run(request: RunRequest, progress: Progress): Promise<Report> {
    const report: unknown = JSON.parse(await this.text({ kind: "run", request: JSON.stringify(request) }, progress));
    if (!isReport(report)) throw new Error("The run did not produce a DocStress report");
    return report;
  }

  async replay(caseJson: Record<string, unknown>): Promise<ReplayResult> {
    return JSON.parse(await this.text({ kind: "replay", body: JSON.stringify(caseJson) })) as ReplayResult;
  }

  async shrink(caseJson: Record<string, unknown>): Promise<ShrinkResult> {
    return JSON.parse(await this.text({ kind: "shrink", body: JSON.stringify(caseJson) })) as ShrinkResult;
  }
}
