/// <reference lib="webworker" />
/**
 * DocStress in the browser: Python (Pyodide) in this worker runs the same package as the command
 * line. The runtime (Pyodide release, pinned wheels, the backend wheel) is the one the legacy
 * demo uses: scripts/build_browser_runtime.py writes it next to the page.
 */
import bootstrapSource from "./pyodide.py?raw";

interface PyodideInterface {
  loadPackage(names: string[], options?: { messageCallback?: (message: string) => void }): Promise<unknown>;
  runPythonAsync(code: string): Promise<unknown>;
  globals: { set(name: string, value: unknown): void };
  toPy(value: unknown): unknown;
}

interface Handlers {
  info(): string;
  run(requestJson: string, progress: (state: string) => void): string;
  replay(caseJson: string): string;
  shrink(caseJson: string): string;
}

interface Manifest {
  pyodide: { index_url: string };
  packages: string[];
  wheels: string[];
}

export type WorkerRequest =
  | { id: number; kind: "init"; runtimeUrl: string }
  | { id: number; kind: "info" }
  | { id: number; kind: "run"; request: string }
  | { id: number; kind: "replay"; body: string }
  | { id: number; kind: "shrink"; body: string };

export type WorkerMessage =
  | { kind: "result"; id: number; result: string | true }
  | { kind: "failure"; id: number; error: string }
  | { kind: "progress"; id: number; state: string }
  | { kind: "stage"; stage: string };

const scope = self as unknown as DedicatedWorkerGlobalScope;
let handlers: Promise<Handlers> | null = null;

function post(message: WorkerMessage) {
  scope.postMessage(message);
}

async function start(runtimeUrl: string): Promise<Handlers> {
  post({ kind: "stage", stage: "Downloading the Python runtime (Pyodide)" });
  const response = await fetch(`${runtimeUrl}manifest.json`, { cache: "no-cache" });
  if (!response.ok) throw new Error(`The demo runtime is missing (${response.status}).`);
  const manifest = (await response.json()) as Manifest;
  const host = new URL(manifest.pyodide.index_url).host;
  const unreachable = (error: unknown) =>
    new Error(
      `The Python runtime could not be downloaded from ${host}. Check the internet connection, ` +
        `or whether a blocker or network policy stops that site. The sample runs work without it. ` +
        `(${error instanceof Error ? error.message : String(error)})`,
    );
  let pyodide: PyodideInterface;
  try {
    const { loadPyodide } = (await import(/* @vite-ignore */ `${manifest.pyodide.index_url}pyodide.mjs`)) as {
      loadPyodide: (options: { indexURL: string }) => Promise<PyodideInterface>;
    };
    pyodide = await loadPyodide({ indexURL: manifest.pyodide.index_url });
    post({ kind: "stage", stage: "Loading Python packages" });
    await pyodide.loadPackage(manifest.packages, { messageCallback: () => undefined });
  } catch (error) {
    throw unreachable(error);
  }
  post({ kind: "stage", stage: "Installing DocStress" });
  const wheelUrls = manifest.wheels.map((file) => new URL(`${runtimeUrl}wheels/${file}`, scope.location.href).href);
  pyodide.globals.set("wheel_urls", pyodide.toPy(wheelUrls));
  await pyodide.runPythonAsync("import micropip\nawait micropip.install(wheel_urls, deps=False)");
  return (await pyodide.runPythonAsync(bootstrapSource)) as Handlers;
}

async function handle(request: WorkerRequest): Promise<string | true> {
  if (request.kind === "init") {
    // A failed start (no network, for example) is forgotten, so "Try again" starts afresh.
    handlers ??= start(request.runtimeUrl).catch((error: unknown) => {
      handlers = null;
      throw error;
    });
    await handlers;
    return true;
  }
  if (!handlers) throw new Error("The Python runtime has not been started.");
  const api = await handlers;
  switch (request.kind) {
    case "info":
      return api.info();
    case "run":
      return api.run(request.request, (state) => post({ kind: "progress", id: request.id, state }));
    case "replay":
      return api.replay(request.body);
    case "shrink":
      return api.shrink(request.body);
  }
}

scope.onmessage = (event: MessageEvent<WorkerRequest>) => {
  const request = event.data;
  handle(request).then(
    (result) => post({ kind: "result", id: request.id, result }),
    (error: unknown) => {
      if (request.kind === "init") handlers = null;
      post({ kind: "failure", id: request.id, error: error instanceof Error ? error.message : String(error) });
    },
  );
};
