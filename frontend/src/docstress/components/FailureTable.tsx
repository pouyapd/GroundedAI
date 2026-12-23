import { useMemo, useState } from "react";

import { STAGE_LABEL } from "../format";
import { FAMILY_LABELS, STAGES, type Report, type Stage } from "../types";

interface Props {
  report: Report;
  target: string;
  onSelect: (key: string) => void;
}

/** Every failing test of one target, filterable: the table view of the heatmap. */
export function FailureTable({ report, target, onSelect }: Props) {
  const [stage, setStage] = useState<Stage | "all">("all");
  const [onlyFlips, setOnlyFlips] = useState(false);
  const rows = useMemo(
    () =>
      report.results.filter(
        (r) =>
          r.target === target &&
          !r.passed &&
          (stage === "all" || r.diagnosis.failed_stage === stage) &&
          (!onlyFlips || r.flipped),
      ),
    [report, target, stage, onlyFlips],
  );
  return (
    <div>
      <div className="ds-filters">
        <label>
          Stage{" "}
          <select value={stage} onChange={(e) => setStage(e.currentTarget.value as Stage | "all")}>
            <option value="all">All stages</option>
            {STAGES.map((s) => (
              <option key={s} value={s}>
                {STAGE_LABEL[s]}
              </option>
            ))}
          </select>
        </label>
        <label>
          <input type="checkbox" checked={onlyFlips} onChange={(e) => setOnlyFlips(e.currentTarget.checked)} /> Only
          flips
        </label>
        <span className="ds-muted">{rows.length} failing tests</span>
      </div>
      <table className="ds-table">
        <thead>
          <tr>
            <th scope="col">Fact</th>
            <th scope="col">Edit</th>
            <th scope="col">Failed at</th>
            <th scope="col">Verdict</th>
            <th scope="col">Answer</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key}>
              <td>{report.suite.facts[r.fact]?.label ?? r.fact}</td>
              <td>
                {FAMILY_LABELS[r.family] ?? r.family}
                <span className="ds-muted"> {r.setting !== r.family ? r.setting.replaceAll("_", " ") : ""}</span>
                {r.flipped && <span className="ds-pill">flip</span>}
              </td>
              <td>
                {r.diagnosis.failed_stage && (
                  <span className={`ds-swatch ds-stage-${r.diagnosis.failed_stage}`} aria-hidden="true" />
                )}{" "}
                {r.diagnosis.failed_stage ? STAGE_LABEL[r.diagnosis.failed_stage] : "–"}
              </td>
              <td>{r.diagnosis.verdict}</td>
              <td>
                <button type="button" className="ds-link" onClick={() => onSelect(r.key)}>
                  {r.observation.answer ? `${r.observation.answer.slice(0, 80)}${r.observation.answer.length > 80 ? "…" : ""}` : "(no answer)"}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
