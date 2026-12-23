import { useEffect, useRef, useState } from "react";

import type { Backend, Info } from "./backend";
import { readReport } from "./backend";
import { FailureTable } from "./components/FailureTable";
import { FailureView } from "./components/FailureView";
import { Heatmap } from "./components/Heatmap";
import { Overview } from "./components/Overview";
import { RunPanel } from "./components/RunPanel";
import { download } from "./format";
import type { Report } from "./types";

interface Props {
  backend: Backend | null;
  sampleUrl?: string;
  startStage?: string;
}

export function App({ backend, sampleUrl }: Props) {
  const [report, setReport] = useState<Report | null>(null);
  const [info, setInfo] = useState<Info | null>(null);
  const [infoError, setInfoError] = useState<string | null>(null);
  const [stage, setStage] = useState<string | null>(null);
  const [target, setTarget] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [view, setView] = useState<"heatmap" | "table">("heatmap");
  const [loadError, setLoadError] = useState<string | null>(null);
  const failureRef = useRef<HTMLDivElement>(null);

  function show(next: Report) {
    setReport(next);
    setSelected(null);
    const names = Object.keys(next.targets);
    setTarget(names.find((n) => !n.startsWith("reference")) ?? names[0] ?? null);
  }

  useEffect(() => {
    if (!sampleUrl) return;
    readReport(sampleUrl).then(show, () => undefined);
  }, [sampleUrl]);

  async function prepareRunner() {
    if (!backend || info) return;
    setInfoError(null);
    setStage(backend.kind === "browser" ? "Starting Python in this browser (first time: about 20 MB)…" : "Connecting…");
    try {
      setInfo(await backend.info());
      setStage(null);
    } catch (e) {
      setStage(null);
      setInfoError(e instanceof Error ? e.message : String(e));
    }
  }

  useEffect(() => {
    // A local server answers at once, so its runner is shown without a start button.
    if (backend?.kind !== "local") return;
    let alive = true;
    backend.info().then(
      (value) => alive && setInfo(value),
      (e: unknown) => alive && setInfoError(e instanceof Error ? e.message : String(e)),
    );
    return () => {
      alive = false;
    };
  }, [backend]);

  useEffect(() => {
    if (selected) failureRef.current?.scrollIntoView?.({ behavior: "smooth", block: "start" });
  }, [selected]);

  async function open(file: File | undefined) {
    if (!file) return;
    setLoadError(null);
    try {
      show(await readReport(file));
    } catch (e) {
      setLoadError(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <div className="ds-app">
      <header className="ds-top">
        <div>
          <p className="ds-brand">DocStress</p>
          <p className="ds-tagline">
            Stress tests for document question answering: controlled edits, known answers, failures traced to the
            stage where they start.
          </p>
        </div>
        <label className="ds-button ds-secondary ds-file">
          Open a report
          <input type="file" accept="application/json,.json" onChange={(e) => void open(e.currentTarget.files?.[0])} />
        </label>
      </header>
      {loadError && (
        <p role="alert" className="ds-bad">
          {loadError}
        </p>
      )}

      {backend ? (
        info ? (
          <RunPanel backend={backend} info={info} onReport={show} />
        ) : (
          <section className="ds-run">
            <h2>Run a test suite</h2>
            {backend.kind === "browser" ? (
              <p>
                Tests run with Python inside this page (nothing is uploaded). Starting the runtime downloads about
                20 MB the first time.
              </p>
            ) : null}
            <button type="button" className="ds-button" onClick={() => void prepareRunner()} disabled={stage !== null}>
              {stage ?? "Start the test runner"}
            </button>
            {infoError && (
              <p role="alert" className="ds-bad">
                {infoError}
              </p>
            )}
          </section>
        )
      ) : (
        <section className="ds-run">
          <h2>Viewer</h2>
          <p className="ds-muted">
            No test runner is connected. Open a report written by <code>docstress run</code>, or start{" "}
            <code>docstress ui</code> to run suites from this page.
          </p>
        </section>
      )}

      {report && target && (
        <main className="ds-results" aria-label="Results">
          <div className="ds-results-head">
            <div>
              <p className="ds-eyebrow">Report · DocStress {report.docstress}</p>
              <h2>{report.suite.title}</h2>
              <p className="ds-muted">
                {report.variants.length} variants, {Object.keys(report.targets).length} targets,{" "}
                {report.results.length} tests.
              </p>
            </div>
            <button type="button" className="ds-button ds-secondary" onClick={() => download("docstress-report.json", report)}>
              Download report
            </button>
          </div>
          <Overview report={report} />

          <section aria-labelledby="ds-map-title">
            <div className="ds-map-head">
              <h2 id="ds-map-title">Failures by fact and edit</h2>
              <div className="ds-filters">
                <label>
                  Target{" "}
                  <select value={target} onChange={(e) => setTarget(e.currentTarget.value)}>
                    {Object.keys(report.targets).map((name) => (
                      <option key={name} value={name}>
                        {name}
                      </option>
                    ))}
                  </select>
                </label>
                <div role="group" aria-label="View" className="ds-toggle">
                  <button type="button" aria-pressed={view === "heatmap"} onClick={() => setView("heatmap")}>
                    Heatmap
                  </button>
                  <button type="button" aria-pressed={view === "table"} onClick={() => setView("table")}>
                    Table
                  </button>
                </div>
              </div>
            </div>
            {view === "heatmap" ? (
              <Heatmap report={report} target={target} selected={selected} onSelect={setSelected} />
            ) : (
              <FailureTable report={report} target={target} onSelect={setSelected} />
            )}
          </section>
          <div ref={failureRef}>
            {selected && (
              <FailureView report={report} testKey={selected} backend={backend} onClose={() => setSelected(null)} />
            )}
          </div>
        </main>
      )}
    </div>
  );
}
