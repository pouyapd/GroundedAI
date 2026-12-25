/** Every test of one target: facts (rows) by edit setting (columns), coloured by failing stage. */
import { useMemo } from "react";

import { STAGE_LETTER, STAGE_NAME, settingName, stageColor } from "../labels";
import { STAGES, columnOf, settingColumns, type Report, type ResultRow } from "../types";
import { useTip } from "./common";
import { ScrollX } from "../ui/ui";

function describe(row: ResultRow): string {
  if (row.passed) return "passed";
  const d = row.diagnosis;
  const stage = d.failed_stage ? STAGE_NAME[d.failed_stage].toLowerCase() : "an unobserved stage";
  const reason = d.stages.find((s) => s.stage === d.failed_stage)?.reason;
  return `failed at ${stage} (${d.verdict})${row.flipped ? ", a flip" : ""}${reason ? `: ${reason}` : ""}`;
}

interface Props {
  report: Report;
  target: string;
  onOpen: (key: string) => void;
}

export function FactMatrix({ report, target, onOpen }: Props) {
  const { frame: tipFrame, show: showTip, hide: hideTip, node: tipNode } = useTip();
  const columns = useMemo(() => settingColumns(report), [report]);
  const facts = useMemo(() => {
    const tested = new Set(report.results.map((r) => r.fact));
    return Object.entries(report.suite.facts).filter(([id]) => tested.has(id));
  }, [report]);
  const cells = useMemo(() => {
    const map = new Map<string, ResultRow>();
    for (const row of report.results) {
      if (row.target !== target) continue;
      const key = `${row.fact}|${columnOf(row)}`;
      const seen = map.get(key);
      if (!seen || (seen.passed && !row.passed)) map.set(key, row);
    }
    return map;
  }, [report, target]);

  return (
    <div className="ds-chart-frame" ref={tipFrame}>
      <ul className="ds-legend" aria-label="Legend">
        <li>
          <span className="ds-legend-key ds-legend-rect ds-cell-pass-key" aria-hidden="true" /> Passed
        </li>
        {STAGES.map((s) => (
          <li key={s}>
            <span className="ds-stage-key ds-stage-key-sm" style={{ background: stageColor(s) }} aria-hidden="true">
              {STAGE_LETTER[s]}
            </span>
            Fails at {STAGE_NAME[s].toLowerCase()}
          </li>
        ))}
        <li>
          <span className="ds-legend-key ds-legend-ring" aria-hidden="true" /> Flip: correct before the edit
        </li>
        <li>
          <span className="ds-legend-key ds-legend-rect ds-matrix-na-key" aria-hidden="true" /> Edit does not apply to this fact
        </li>
      </ul>
      <ScrollX label="Matrix of facts by edit">
        <table className="ds-matrix" aria-label={`Outcomes of ${target}: facts by edit`}>
          <thead>
            <tr>
              <th scope="col">Fact</th>
              {columns.map((c) => (
                <th key={c.setting} scope="col" className="ds-matrix-col">
                  <span>{settingName(c.setting)}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {facts.map(([factId, fact]) => (
              <tr key={factId}>
                <th scope="row">
                  {fact.label} <span className="ds-muted">{fact.value}</span>
                </th>
                {columns.map((c) => {
                  const row = cells.get(`${factId}|${c.setting}`);
                  if (!row) {
                    return (
                      <td key={c.setting}>
                        <span className="ds-matrix-cell ds-matrix-na" role="img" aria-label="Edit does not apply to this fact" />
                      </td>
                    );
                  }
                  const stage = row.diagnosis.failed_stage;
                  const label = `${fact.label}, ${settingName(c.setting)}: ${describe(row)}`;
                  const content = (
                    <>
                      <div className="ds-tip-title">{fact.label}</div>
                      <div className="ds-tip-note">{settingName(c.setting)}</div>
                      <div className="ds-tip-row">
                        <strong>{row.passed ? "Passed" : "Failed"}</strong>
                        <span>{describe(row)}</span>
                      </div>
                    </>
                  );
                  return (
                    <td key={c.setting}>
                      <button
                        type="button"
                        className={`ds-matrix-cell${row.passed ? " ds-matrix-pass" : ""}${row.flipped ? " ds-matrix-flip" : ""}`}
                        style={!row.passed && stage ? { background: stageColor(stage) } : undefined}
                        aria-label={label}
                        onClick={() => !row.passed && onOpen(row.key)}
                        onMouseMove={(event) => showTip(event, content)}
                        onMouseLeave={hideTip}
                        onFocus={(event) => showTip(event.currentTarget.getBoundingClientRect(), content)}
                        onBlur={hideTip}
                      >
                        {!row.passed && stage ? STAGE_LETTER[stage] : !row.passed ? "?" : ""}
                      </button>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollX>
      {tipNode}
    </div>
  );
}
