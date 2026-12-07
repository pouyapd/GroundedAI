/// <reference lib="webworker" />
/**
 * The demo's backend: GroundedAI's FastAPI application running in Pyodide inside this worker.
 * Python packages come from the pinned Pyodide release on jsDelivr and from wheels served
 * next to the page (scripts/build_browser_runtime.py); nothing is installed from PyPI here.
 */
import bootstrapSource from "./bootstrap.py?raw";
import {
  DATA_DIR,
  type PreparedQuery,
  type RuntimeManifest,
  type WireResponse,
  type WorkerMessage,
  type WorkerRequest,
} from "./protocol";

/** The part of Emscripten's file system API used here (exposed by Pyodide as pyodide.FS). */
interface EmscriptenFS {
  mkdirTree(path: string): void;
  mount(type: unknown, options: object, mountpoint: string): void;
  filesystems: { IDBFS: unknown };
  syncfs(populate: boolean, callback: (error: unknown) => void): void;
}

interface PyodideInterface {
  loadPackage(names: string[], options?: { messageCallback?: (message: string) => void }): Promise<unknown>;
  runPythonAsync(code: string): Promise<unknown>;
  globals: { set(name: string, value: unknown): void };
  toPy(value: unknown): unknown;
  FS: EmscriptenFS;
}

interface Handlers {
  fetch(method: string, path: string, headersJson: string, body?: Uint8Array): Promise<WireResponse>;
  prepare(body: string): Promise<PreparedQuery>;
  answer(body: string, reply?: string): Promise<WireResponse>;
  select(generator: string, model?: string): void;
  checkpoint(): void;
}

const scope = self as unknown as DedicatedWorkerGlobalScope;
let handlers: Promise<Handlers> | null = null;
let fs: EmscriptenFS | null = null;
/** Whether the visitor chose to keep their documents in this browser (IndexedDB). */
let persist = false;

function syncfs(populate: boolean): Promise<void> {
  const files = fs;
  if (!files) return Promise.resolve();
  return new Promise((resolve, reject) => files.syncfs(populate, (error) => (error ? reject(error) : resolve())));
}

/** Copies the data directory to IndexedDB after the database has written everything to its
 * main file. Failing to save does not fail the request: the page reports it. */
async function save(api: Handlers): Promise<void> {
  if (!persist) return;
  try {
    api.checkpoint();
    await syncfs(false);
    post({ kind: "storage", saved: true, detail: "Your documents are kept in this browser." });
  } catch (error) {
    post({ kind: "storage", saved: false, detail: error instanceof Error ? error.message : String(error) });
  }
}

function post(message: WorkerMessage, transfer: Transferable[] = []) {
  scope.postMessage(message, transfer);
}

async function start(runtimeUrl: string, keep: boolean): Promise<Handlers> {
  post({ kind: "progress", stage: "Downloading the Python runtime (Pyodide)" });
  const manifestResponse = await fetch(`${runtimeUrl}manifest.json`, { cache: "no-cache" });
  if (!manifestResponse.ok) throw new Error(`The demo runtime is missing (${manifestResponse.status}).`);
  const manifest = (await manifestResponse.json()) as RuntimeManifest;
  const { loadPyodide } = (await import(/* @vite-ignore */ `${manifest.pyodide.index_url}pyodide.mjs`)) as {
    loadPyodide: (options: { indexURL: string }) => Promise<PyodideInterface>;
  };
  const pyodide = await loadPyodide({ indexURL: manifest.pyodide.index_url });
  post({ kind: "progress", stage: "Loading Python packages" });
  await pyodide.loadPackage(manifest.packages, { messageCallback: () => undefined });
  post({ kind: "progress", stage: "Installing GroundedAI" });
  const wheelUrls = manifest.wheels.map((file) => new URL(`${runtimeUrl}wheels/${file}`, scope.location.href).href);
  pyodide.globals.set("wheel_urls", pyodide.toPy(wheelUrls));
  await pyodide.runPythonAsync("import micropip\nawait micropip.install(wheel_urls, deps=False)");
  // The data directory is in memory unless the visitor keeps documents; IndexedDB is read
  // here and written only by save(), so nothing is stored without that choice.
  pyodide.FS.mkdirTree(DATA_DIR);
  pyodide.FS.mount(pyodide.FS.filesystems.IDBFS, {}, DATA_DIR);
  fs = pyodide.FS;
  persist = keep;
  if (persist) {
    post({ kind: "progress", stage: "Restoring the documents kept in this browser" });
    try {
      await syncfs(true);
    } catch (error) {
      post({ kind: "storage", saved: false, detail: `Stored documents could not be read: ${String(error)}` });
    }
  }
  post({ kind: "progress", stage: "Starting the application (database and migrations)" });
  return (await pyodide.runPythonAsync(bootstrapSource)) as Handlers;
}

/** A plain copy of a response from Python, whose body can be transferred without touching
 * Pyodide's memory. */
function wire(response: WireResponse): { result: WireResponse; transfer: Transferable[] } {
  const body = new Uint8Array(response.body);
  return {
    result: { status: response.status, headers: response.headers.map(([k, v]) => [k, v]), body },
    transfer: [body.buffer],
  };
}

async function handle(request: WorkerRequest): Promise<{ result: unknown; transfer: Transferable[] }> {
  if (request.kind === "init") {
    handlers ??= start(request.runtimeUrl, request.persist === true);
    await handlers;
    return { result: true, transfer: [] };
  }
  if (!handlers) throw new Error("The demo runtime has not been started.");
  const api = await handlers;
  if (request.kind === "fetch") {
    const headers = JSON.stringify(Object.fromEntries(request.headers));
    const response = wire(await api.fetch(request.method, request.path, headers, request.body));
    if (!["GET", "HEAD"].includes(request.method)) await save(api);
    return response;
  }
  if (request.kind === "persist") {
    persist = request.on;
    await save(api);
    return { result: true, transfer: [] };
  }
  if (request.kind === "prepare") return { result: await api.prepare(request.body), transfer: [] };
  if (request.kind === "answer") {
    return wire(await api.answer(request.body, request.reply));
  }
  api.select(request.generator, request.model);
  return { result: true, transfer: [] };
}

scope.onmessage = (event: MessageEvent<WorkerRequest>) => {
  const request = event.data;
  handle(request).then(
    ({ result, transfer }) => post({ kind: "result", id: request.id, result }, transfer),
    (error: unknown) => {
      if (request.kind === "init") handlers = null;
      post({ kind: "failure", id: request.id, error: error instanceof Error ? error.message : String(error) });
    },
  );
};
