/**
 * The workspace: where tests run (local server, this browser, or viewer only), the catalog of
 * suites and targets, the runs (sample, saved, opened), the run in progress, replay and shrink.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import {
  RunCancelledError,
  readCatalog,
  readReport,
  type Backend,
  type Info,
  type ReplayResult,
  type RunProgress,
  type RunRequest,
  type ShrinkResult,
} from "../backend";
import type { BrowserBackend } from "../browserBackend";
import { caseFromReport, type Report } from "../types";
import { sameReport } from "./reportIdentity";
import { navigate, parseHash } from "./router";
import { MAX_SAVED_RUNS, clearRuns, deleteRun, loadRuns, saveRun, type StoredRun } from "./storage";

export type RunSource = "sample" | "browser" | "local" | "file";

export interface RunEntry {
  id: string;
  label: string;
  source: RunSource;
  createdAt: string | null;
  durationMs: number | null;
  request: RunRequest | null;
  report: Report;
  saved: boolean;
}

export type ExecutionStatus = "idle" | "starting" | "running" | "finished" | "failed" | "cancelled";

export interface Execution {
  status: ExecutionStatus;
  request: RunRequest | null;
  progress: RunProgress | null;
  startedAt: number | null;
  endedAt: number | null;
  error: string | null;
  runId: string | null;
  log: { at: number; variant: string }[];
}

export interface Toast {
  id: number;
  tone: "success" | "error" | "info";
  title: string;
  body?: string;
}

type ReplayState = ReplayResult | "running" | { error: string };
type ShrinkState = ShrinkResult | "running" | { error: string };

interface Workspace {
  backend: Backend | null;
  mode: "local" | "browser" | "viewer";
  catalog: Info | null;
  catalogState: "loading" | "ready" | "missing";
  runtimeStage: string | null;
  runtimeReady: boolean;
  startRuntime: () => Promise<void>;
  runs: RunEntry[];
  runsLoading: boolean;
  activeRun: RunEntry | null;
  setActiveRun: (id: string) => void;
  getRun: (id: string | null | undefined) => RunEntry | null;
  openReportFile: (file: File) => Promise<void>;
  removeRun: (id: string) => Promise<void>;
  clearSavedRuns: () => Promise<void>;
  storageAvailable: boolean;
  execution: Execution;
  startRun: (request: RunRequest) => Promise<void>;
  cancelRun: () => Promise<void>;
  resetExecution: () => void;
  replays: Record<string, ReplayState>;
  shrinks: Record<string, ShrinkState>;
  replay: (runId: string, key: string) => Promise<void>;
  shrink: (runId: string, key: string) => Promise<ShrinkResult | null>;
  suiteId: string;
  setSuiteId: (id: string) => void;
  httpUrl: string;
  setHttpUrl: (url: string) => void;
  toasts: Toast[];
  notify: (toast: Omit<Toast, "id">) => void;
  dismiss: (id: number) => void;
}

const Context = createContext<Workspace | null>(null);

export function useWorkspace(): Workspace {
  const value = useContext(Context);
  if (!value) throw new Error("useWorkspace outside WorkspaceProvider");
  return value;
}

const IDLE: Execution = {
  status: "idle",
  request: null,
  progress: null,
  startedAt: null,
  endedAt: null,
  error: null,
  runId: null,
  log: [],
};

function runLabel(request: RunRequest, report: Report): string {
  const targets = Object.keys(report.targets).length;
  const families = request.families?.length;
  const facts = request.facts?.length;
  return [
    `${targets} target${targets === 1 ? "" : "s"}`,
    families && families < 6 ? `${families} edit famil${families === 1 ? "y" : "ies"}` : "all edits",
    facts ? `${facts} fact${facts === 1 ? "" : "s"}` : null,
  ]
    .filter(Boolean)
    .join(" · ");
}

function readSession(key: string): string {
  try {
    return window.sessionStorage.getItem(key) ?? "";
  } catch {
    return "";
  }
}

function writeSession(key: string, value: string) {
  try {
    window.sessionStorage.setItem(key, value);
  } catch {
    // Storage blocked: the selection simply is not remembered.
  }
}

/** The run this tab shows, kept across reloads (per tab, never sent anywhere). */
const SELECTED_RUN_KEY = "docstress.selectedRun";

interface Props {
  backend: Backend | null;
  sampleUrl?: string;
  catalogUrl?: string;
  /** Runs to start with (tests, or a report opened from elsewhere). */
  initialRuns?: RunEntry[];
  children: ReactNode;
}

export function WorkspaceProvider({ backend, sampleUrl, catalogUrl, initialRuns, children }: Props) {
  const mode = backend?.kind ?? "viewer";
  const [catalog, setCatalog] = useState<Info | null>(null);
  const [catalogState, setCatalogState] = useState<"loading" | "ready" | "missing">("loading");
  const [runtimeStage, setRuntimeStage] = useState<string | null>(null);
  const [runtimeReady, setRuntimeReady] = useState(mode === "local");
  const [runs, setRuns] = useState<RunEntry[]>(initialRuns ?? []);
  const [runsLoading, setRunsLoading] = useState(!initialRuns);
  const [activeId, setActiveId] = useState<string | null>(initialRuns?.[0]?.id ?? null);
  const [storageAvailable, setStorageAvailable] = useState(typeof indexedDB !== "undefined");
  const [execution, setExecution] = useState<Execution>(IDLE);
  const [replays, setReplays] = useState<Record<string, ReplayState>>({});
  const [shrinks, setShrinks] = useState<Record<string, ShrinkState>>({});
  const [suiteId, setSuiteId] = useState("arden_hx200");
  const [httpUrl, setHttpUrlState] = useState(() => readSession("docstress.httpUrl"));
  const [toasts, setToasts] = useState<Toast[]>([]);
  const nextToast = useRef(1);

  const notify = useCallback((toast: Omit<Toast, "id">) => {
    const id = nextToast.current++;
    setToasts((list) => [...list.slice(-3), { ...toast, id }]);
    window.setTimeout(() => setToasts((list) => list.filter((t) => t.id !== id)), toast.tone === "error" ? 9000 : 5000);
  }, []);
  const dismiss = useCallback((id: number) => setToasts((list) => list.filter((t) => t.id !== id)), []);

  // Catalog: the local server answers at once; the browser demo ships a static copy.
  useEffect(() => {
    let alive = true;
    const load = async (): Promise<Info | null> => {
      if (backend?.kind === "local") return backend.info();
      return catalogUrl ? readCatalog(catalogUrl) : null;
    };
    load().then(
      (value) => {
        if (!alive) return;
        setCatalog(value);
        setCatalogState(value ? "ready" : "missing");
      },
      () => alive && setCatalogState("missing"),
    );
    return () => {
      alive = false;
    };
  }, [backend, catalogUrl]);

  // Runtime start-up messages of the in-browser runner.
  useEffect(() => {
    if (backend?.kind !== "browser") return;
    return (backend as BrowserBackend).onStage((stage) => {
      setRuntimeStage(stage);
      setRuntimeReady((backend as BrowserBackend).isStarted);
    });
  }, [backend]);

  // Runs: the sample shipped with the page, then the runs saved in this browser.
  useEffect(() => {
    if (initialRuns) return;
    let alive = true;
    const sample = sampleUrl
      ? readReport(sampleUrl).then(
          (report): RunEntry => ({
            id: "sample",
            label: "Sample run: all edit families, 3 targets",
            source: "sample",
            createdAt: null,
            durationMs: null,
            request: null,
            report,
            saved: false,
          }),
          () => null,
        )
      : Promise.resolve(null);
    Promise.all([sample, loadRuns()]).then(([sampleRun, stored]) => {
      if (!alive) return;
      const saved: RunEntry[] = stored.map((s) => ({ ...s, request: s.request as RunRequest | null, saved: true }));
      const all = [...saved, ...(sampleRun ? [sampleRun] : [])];
      setRuns((current) => [...current, ...all.filter((r) => !current.some((c) => c.id === r.id))]);
      // After a reload, show the run this tab showed before, if it still exists.
      const remembered = readSession(SELECTED_RUN_KEY);
      const known = (id: string) => all.some((r) => r.id === id);
      setActiveId((current) => current ?? (remembered && known(remembered) ? remembered : null) ?? saved[0]?.id ?? sampleRun?.id ?? null);
      setRunsLoading(false);
    });
    return () => {
      alive = false;
    };
  }, [sampleUrl, initialRuns]);

  // Selecting a run also moves a page whose address names another run (failure list or detail) to the selected one,
  // so the page and the run selector never disagree.
  const selectRun = useCallback((id: string) => {
    setActiveId(id);
    if (typeof window === "undefined") return;
    const { path, params } = parseHash(window.location.hash);
    if (path[0] !== "failures") return;
    const named = path[1] && path[2] ? path[1] : params.get("run");
    if (!named || named === id) return;
    navigate(["failures"], { ...Object.fromEntries(params), run: id }, true);
  }, []);

  useEffect(() => {
    if (activeId) writeSession(SELECTED_RUN_KEY, activeId);
  }, [activeId]);

  const runsRef = useRef(runs);
  useEffect(() => {
    runsRef.current = runs;
  }, [runs]);

  const getRun = useCallback((id: string | null | undefined) => runs.find((r) => r.id === id) ?? null, [runs]);
  const activeRun = useMemo(() => runs.find((r) => r.id === activeId) ?? runs[0] ?? null, [runs, activeId]);

  const addRun = useCallback(
    async (entry: RunEntry) => {
      setRuns((list) => [entry, ...list.filter((r) => r.id !== entry.id)]);
      setActiveId(entry.id);
      if (entry.source === "file") return;
      const stored: StoredRun = {
        id: entry.id,
        label: entry.label,
        source: entry.source === "sample" ? "file" : entry.source,
        createdAt: entry.createdAt ?? new Date().toISOString(),
        durationMs: entry.durationMs,
        request: entry.request as Record<string, unknown> | null,
        report: entry.report,
      };
      const ok = await saveRun(stored);
      setStorageAvailable(ok);
      if (ok) {
        setRuns((list) => list.map((r) => (r.id === entry.id ? { ...r, saved: true } : r)));
        // Keep the newest saved runs only.
        const saved = (await loadRuns()).slice(MAX_SAVED_RUNS);
        for (const old of saved) await deleteRun(old.id);
        if (saved.length) setRuns((list) => list.filter((r) => !saved.some((s) => s.id === r.id)));
      }
    },
    [],
  );

  const openReportFile = useCallback(
    async (file: File) => {
      try {
        const report = await readReport(file);
        // The same content already in the list (the sample, a saved run, an earlier import): show that one.
        const existing = runsRef.current.find((r) => sameReport(r.report, report));
        if (existing) {
          setActiveId(existing.id);
          notify({
            tone: "info",
            title: "Already open",
            body: `${file.name} has the same content as “${existing.source === "sample" ? "Sample run" : existing.label}”, which is now shown.`,
          });
          return;
        }
        await addRun({
          id: `file-${Date.now().toString(36)}`,
          label: file.name,
          source: "file",
          createdAt: new Date().toISOString(),
          durationMs: null,
          request: null,
          report,
          saved: false,
        });
        notify({ tone: "success", title: "Report opened", body: `${file.name}. Opened files stay until the page is closed or reloaded.` });
      } catch (error) {
        notify({ tone: "error", title: "Could not open the report", body: error instanceof Error ? error.message : String(error) });
      }
    },
    [addRun, notify],
  );

  const removeRun = useCallback(async (id: string) => {
    await deleteRun(id);
    setRuns((list) => list.filter((r) => r.id !== id));
    setActiveId((current) => (current === id ? null : current));
  }, []);

  const clearSavedRuns = useCallback(async () => {
    await clearRuns();
    setRuns((list) => list.filter((r) => !r.saved));
    setActiveId(null);
  }, []);

  const startRuntime = useCallback(async () => {
    if (backend?.kind !== "browser") return;
    try {
      await (backend as BrowserBackend).start();
      setRuntimeReady(true);
    } catch (error) {
      notify({
        tone: "error",
        title: "The Python runtime did not start",
        body: error instanceof Error ? error.message : String(error),
      });
    }
  }, [backend, notify]);

  const startRun = useCallback(
    async (request: RunRequest) => {
      if (!backend) return;
      const startedAt = Date.now();
      setExecution({ ...IDLE, status: backend.kind === "browser" && !runtimeReady ? "starting" : "running", request, startedAt });
      try {
        const report = await backend.run(request, (progress) =>
          setExecution((current) => ({
            ...current,
            status: "running",
            progress,
            log:
              progress.last && current.log.at(-1)?.variant !== progress.last
                ? [...current.log.slice(-49), { at: Date.now(), variant: progress.last }]
                : current.log,
          })),
        );
        if (backend.kind === "browser") setRuntimeReady(true);
        const endedAt = Date.now();
        const id = `run-${new Date(startedAt).toISOString().replace(/[-:.TZ]/g, "").slice(0, 14)}`;
        await addRun({
          id,
          label: runLabel(request, report),
          source: backend.kind,
          createdAt: new Date(startedAt).toISOString(),
          durationMs: endedAt - startedAt,
          request,
          report,
          saved: false,
        });
        setExecution((current) => ({ ...current, status: "finished", endedAt, runId: id }));
        const failures = report.results.filter((r) => !r.passed).length;
        notify({
          tone: "success",
          title: "Run finished",
          body: `${report.results.length} tests, ${failures} failure${failures === 1 ? "" : "s"}, in ${Math.round((endedAt - startedAt) / 1000)} s.`,
        });
      } catch (error) {
        const cancelled = error instanceof RunCancelledError;
        setExecution((current) => ({
          ...current,
          status: cancelled ? "cancelled" : "failed",
          endedAt: Date.now(),
          error: cancelled ? null : error instanceof Error ? error.message : String(error),
        }));
        if (backend.kind === "browser" && cancelled) setRuntimeReady(false);
        notify(
          cancelled
            ? { tone: "info", title: "Run stopped", body: "No report was saved." }
            : { tone: "error", title: "The run failed", body: error instanceof Error ? error.message : String(error) },
        );
      }
    },
    [backend, runtimeReady, addRun, notify],
  );

  const cancelRun = useCallback(async () => {
    await backend?.cancel();
  }, [backend]);

  const resetExecution = useCallback(() => setExecution(IDLE), []);

  const replay = useCallback(
    async (runId: string, key: string) => {
      const run = runs.find((r) => r.id === runId);
      if (!backend || !run) return;
      const id = `${runId}::${key}`;
      setReplays((map) => ({ ...map, [id]: "running" }));
      try {
        const result = await backend.replay(caseFromReport(run.report, key));
        setReplays((map) => ({ ...map, [id]: result }));
        notify(
          result.reproduced
            ? { tone: "success", title: "Reproduced", body: "Byte-identical PDFs and the same diagnosis." }
            : { tone: "error", title: "Not reproduced", body: result.differences.join("; ") },
        );
      } catch (error) {
        const message = error instanceof Error ? error.message : String(error);
        setReplays((map) => ({ ...map, [id]: { error: message } }));
        notify({ tone: "error", title: "Replay failed", body: message });
      }
    },
    [backend, runs, notify],
  );

  const shrink = useCallback(
    async (runId: string, key: string): Promise<ShrinkResult | null> => {
      const run = runs.find((r) => r.id === runId);
      if (!backend || !run) return null;
      const id = `${runId}::${key}`;
      setShrinks((map) => ({ ...map, [id]: "running" }));
      try {
        const result = await backend.shrink(caseFromReport(run.report, key));
        setShrinks((map) => ({ ...map, [id]: result }));
        return result;
      } catch (error) {
        const message = error instanceof Error ? error.message : String(error);
        setShrinks((map) => ({ ...map, [id]: { error: message } }));
        notify({ tone: "error", title: "Shrinking failed", body: message });
        return null;
      }
    },
    [backend, runs, notify],
  );

  const setHttpUrl = useCallback((url: string) => {
    setHttpUrlState(url);
    try {
      // Session only: closed with the tab, never written to disk by DocStress.
      window.sessionStorage.setItem("docstress.httpUrl", url);
    } catch {
      // ignore
    }
  }, []);

  const value: Workspace = {
    backend,
    mode,
    catalog,
    catalogState,
    runtimeStage,
    runtimeReady,
    startRuntime,
    runs,
    runsLoading,
    activeRun,
    setActiveRun: selectRun,
    getRun,
    openReportFile,
    removeRun,
    clearSavedRuns,
    storageAvailable,
    execution,
    startRun,
    cancelRun,
    resetExecution,
    replays,
    shrinks,
    replay,
    shrink,
    suiteId,
    setSuiteId,
    httpUrl,
    setHttpUrl,
    toasts,
    notify,
    dismiss,
  };
  return <Context.Provider value={value}>{children}</Context.Provider>;
}
