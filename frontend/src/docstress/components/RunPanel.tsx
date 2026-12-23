import { useState } from "react";

import type { Backend, Info } from "../backend";
import { FAMILY_LABELS, type Report } from "../types";

interface Props {
  backend: Backend;
  info: Info;
  onReport: (report: Report) => void;
}

const DEFAULT_TARGETS = ["reference", "naive", "grounded"];

export function RunPanel({ backend, info, onReport }: Props) {
  const [suiteId, setSuiteId] = useState(info.suites[0]?.id ?? "");
  const [targets, setTargets] = useState<string[]>(
    DEFAULT_TARGETS.filter((t) => info.targets.some((x) => x.name === t)),
  );
  const [families, setFamilies] = useState<string[]>(info.families);
  const [facts, setFacts] = useState<string[]>([]);
  const [progress, setProgress] = useState<{ done: number; total: number; last?: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const suite = info.suites.find((s) => s.id === suiteId);

  const toggle = (list: string[], value: string) =>
    list.includes(value) ? list.filter((v) => v !== value) : [...list, value];

  async function run() {
    setError(null);
    setProgress({ done: 0, total: 1 });
    try {
      const report = await backend.run(
        { suite: suiteId, targets, families, facts: facts.length ? facts : undefined },
        (done, total, last) => setProgress({ done, total, last }),
      );
      setProgress(null);
      onReport(report);
    } catch (e) {
      setProgress(null);
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  const running = progress !== null;
  return (
    <section aria-labelledby="ds-run-title" className="ds-run">
      <h2 id="ds-run-title">Run a test suite</h2>
      <p className="ds-muted">
        Runs on: <strong>{backend.label}</strong>. Every edit is applied to freshly rendered PDFs, each target
        gets a fresh index per edit, and every answer is checked against the known ground truth.
      </p>
      <div className="ds-run-grid">
        <fieldset>
          <legend>Document suite</legend>
          {info.suites.map((s) => (
            <label key={s.id} className="ds-choice">
              <input
                type="radio"
                name="suite"
                value={s.id}
                checked={suiteId === s.id}
                onChange={() => setSuiteId(s.id)}
                disabled={running}
              />
              <span>
                <strong>{s.title}</strong>
                <span className="ds-muted">
                  {" "}
                  {s.documents.length} documents, {s.facts.length} facts, {s.questions} questions
                </span>
              </span>
            </label>
          ))}
          {suite && <p className="ds-small ds-muted">{suite.description}</p>}
        </fieldset>
        <fieldset>
          <legend>Targets</legend>
          {info.targets.map((t) => (
            <label key={t.name} className="ds-choice">
              <input
                type="checkbox"
                checked={targets.includes(t.name)}
                onChange={() => setTargets(toggle(targets, t.name))}
                disabled={running}
              />
              <span>
                <strong>{t.name}</strong> <span className="ds-muted">{t.description}</span>
              </span>
            </label>
          ))}
        </fieldset>
        <fieldset>
          <legend>Edits</legend>
          {info.families.map((f) => (
            <label key={f} className="ds-choice">
              <input
                type="checkbox"
                checked={families.includes(f)}
                onChange={() => setFamilies(toggle(families, f))}
                disabled={running}
              />
              <span>{FAMILY_LABELS[f] ?? f}</span>
            </label>
          ))}
          {suite && (
            <label className="ds-select">
              <span>Facts (none selected = all)</span>
              <select
                multiple
                value={facts}
                onChange={(e) => setFacts([...e.currentTarget.selectedOptions].map((o) => o.value))}
                disabled={running}
                size={Math.min(6, suite.facts.length)}
              >
                {suite.facts.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.label} ({f.value})
                  </option>
                ))}
              </select>
            </label>
          )}
        </fieldset>
      </div>
      <div className="ds-actions">
        <button
          type="button"
          className="ds-button"
          onClick={run}
          disabled={running || !targets.length || !families.length}
        >
          {running ? "Running…" : "Run tests"}
        </button>
        {progress && (
          <div className="ds-progress" role="status" aria-live="polite">
            <progress max={progress.total} value={progress.done} />
            <span>
              {progress.done} of {progress.total} variants{progress.last ? ` · ${progress.last}` : ""}
            </span>
          </div>
        )}
      </div>
      {error && (
        <p role="alert" className="ds-bad">
          {error}
        </p>
      )}
    </section>
  );
}
