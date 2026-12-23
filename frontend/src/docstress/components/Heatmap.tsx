import { useMemo, useState } from "react";

import { STAGE_LABEL, STAGE_LETTER } from "../format";
import { STAGES, columnOf, settingColumns, type Report, type ResultRow } from "../types";

interface Props {
  report: Report;
  target: string;
  selected: string | null;
  onSelect: (key: string) => void;
}

function describe(row: ResultRow): string {
  const d = row.diagnosis;
  if (d.passed) return "passed";
  const stage = d.failed_stage ? STAGE_LABEL[d.failed_stage] : "unattributed";
  const reason = d.stages.find((s) => s.stage === d.failed_stage)?.reason ?? "";
  return `failed at ${stage.toLowerCase()} (${d.verdict})${row.flipped ? ", a flip" : ""}${reason ? `: ${reason}` : ""}`;
}

export function Heatmap({ report, target, selected, onSelect }: Props) {
  const columns = useMemo(() => settingColumns(report), [report]);
  const facts = useMemo(() => {
    // Only the facts the run tested (a run can be limited to some of them).
    const tested = new Set(report.results.map((row) => row.fact));
    return Object.entries(report.suite.facts).filter(([id]) => tested.has(id));
  }, [report]);
  const [hover, setHover] = useState<{ row: ResultRow; x: number; y: number } | null>(null);

  const cells = useMemo(() => {
    const map = new Map<string, ResultRow>();
    for (const row of report.results) {
      if (row.target !== target) continue;
      const key = `${row.fact}|${columnOf(row)}`;
      const seen = map.get(key);
      // One question per fact in the built-in suites; with more, a failing one is shown.
      if (!seen || (seen.passed && !row.passed)) map.set(key, row);
    }
    return map;
  }, [report, target]);

  return (
    <div className="ds-heatmap-wrap">
      <ul className="ds-legend" aria-label="Legend">
        <li>
          <span className="ds-cell ds-cell-pass" aria-hidden="true" /> Passed
        </li>
        {STAGES.map((stage) => (
          <li key={stage}>
            <span className={`ds-cell ds-stage-${stage}`} aria-hidden="true">
              {STAGE_LETTER[stage]}
            </span>{" "}
            Failed at {STAGE_LABEL[stage].toLowerCase()}
          </li>
        ))}
        <li>
          <span className="ds-cell ds-cell-pass ds-flip" aria-hidden="true" /> Flip: correct before the edit
        </li>
        <li>
          <span className="ds-cell ds-cell-none" aria-hidden="true" /> Edit does not apply
        </li>
      </ul>
      <div className="ds-heatmap-scroll">
        <table className="ds-heatmap" aria-label={`Outcomes of ${target}: facts by edit`}>
          <thead>
            <tr>
              <th scope="col" className="ds-corner">
                Fact
              </th>
              {columns.map((c) => (
                <th key={c.setting} scope="col" className={`ds-colhead ds-fam-${c.family}`}>
                  <span>{c.label}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {facts.map(([factId, fact]) => (
              <tr key={factId}>
                <th scope="row" className="ds-rowhead">
                  {fact.label}
                  <span className="ds-muted"> {fact.value}</span>
                </th>
                {columns.map((c) => {
                  const row = cells.get(`${factId}|${c.setting}`);
                  if (!row)
                    return (
                      <td key={c.setting}>
                        <span className="ds-cell ds-cell-none" aria-label="does not apply" />
                      </td>
                    );
                  const stage = row.diagnosis.failed_stage;
                  const cls = row.passed ? "ds-cell-pass" : stage ? `ds-stage-${stage}` : "ds-cell-unattributed";
                  return (
                    <td key={c.setting}>
                      <button
                        type="button"
                        className={`ds-cell ${cls}${row.flipped ? " ds-flip" : ""}${selected === row.key ? " ds-selected" : ""}`}
                        aria-label={`${fact.label}, ${c.label}: ${describe(row)}`}
                        aria-pressed={selected === row.key}
                        onClick={() => onSelect(row.key)}
                        onMouseEnter={(e) => setHover({ row, x: e.clientX, y: e.clientY })}
                        onMouseMove={(e) => setHover({ row, x: e.clientX, y: e.clientY })}
                        onMouseLeave={() => setHover(null)}
                        onFocus={(e) => {
                          const r = e.currentTarget.getBoundingClientRect();
                          setHover({ row, x: r.right, y: r.bottom });
                        }}
                        onBlur={() => setHover(null)}
                      >
                        {!row.passed && stage ? STAGE_LETTER[stage] : ""}
                      </button>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {hover && (
        <div className="ds-tooltip" role="tooltip" style={{ left: hover.x + 12, top: hover.y + 12 }}>
          <strong>{report.suite.facts[hover.row.fact]?.label}</strong>
          <span>{report.variants.find((v) => v.id === hover.row.variant)?.description}</span>
          <span>
            Expected <b>{hover.row.expectation.expected}</b>
            {hover.row.expectation.forbidden.length > 0 && <> (not {hover.row.expectation.forbidden.join(", ")})</>}
          </span>
          <span className={hover.row.passed ? "ds-ok" : "ds-bad"}>{describe(hover.row)}</span>
        </div>
      )}
    </div>
  );
}
