/** Failures by edit family (rows) and the stage where each failure starts (columns). */
import { pct } from "../format";
import { FAMILY_HINT, STAGE_LETTER, STAGE_NAME, familyName, stageColor } from "../labels";
import { EDIT_FAMILIES, type FamilyStageCell } from "../metrics";
import { STAGES, type Stage } from "../types";
import { useTip } from "./common";

interface Props {
  cells: FamilyStageCell[];
  measure: "count" | "rate";
  onOpen?: (family: string, stage: Stage) => void;
  caption: string;
}

export function StageHeatmap({ cells, measure, onOpen, caption }: Props) {
  const { frame: tipFrame, show: showTip, hide: hideTip, node: tipNode } = useTip();
  const max = Math.max(1, ...cells.map((c) => (measure === "count" ? c.failures : (c.rate ?? 0))));
  const cell = (family: string, stage: Stage) => cells.find((c) => c.family === family && c.stage === stage)!;

  return (
    <div className="ds-chart-frame" ref={tipFrame}>
      <table className="ds-stage-heatmap">
        <caption className="ds-sr-only">{caption}</caption>
        <colgroup>
          <col className="ds-hm-col-label" />
          {STAGES.map((stage) => (
            <col key={stage} />
          ))}
        </colgroup>
        <thead>
          <tr>
            <th scope="col" className="ds-sr-only">
              Edit family
            </th>
            {STAGES.map((stage) => (
              <th key={stage} scope="col">
                <span className="ds-stage-key" style={{ background: stageColor(stage) }} aria-hidden="true">
                  {STAGE_LETTER[stage]}
                </span>
                <span className="ds-hm-stage-name">{STAGE_NAME[stage]}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {EDIT_FAMILIES.map((family) => {
            const tests = cell(family, "extraction").tests;
            return (
              <tr key={family}>
                <th scope="row">
                  <span className="ds-hm-family">{familyName(family)}</span>
                  <span className="ds-hm-sub">{tests ? `${tests} tests` : "not run"}</span>
                </th>
                {STAGES.map((stage) => {
                  const c = cell(family, stage);
                  const value = measure === "count" ? c.failures : (c.rate ?? 0);
                  const strength = c.tests ? value / max : 0;
                  const label = c.tests ? (measure === "count" ? String(c.failures) : pct(c.rate)) : "–";
                  const description = c.tests
                    ? `${familyName(family)}, ${STAGE_NAME[stage]}: ${c.failures} of ${c.tests} tests fail first at this stage (${pct(c.rate)})`
                    : `${familyName(family)}: not run`;
                  const content = (
                    <>
                      <div className="ds-tip-title">
                        {familyName(family)} · {STAGE_NAME[stage]}
                      </div>
                      <div className="ds-tip-row">
                        <strong>{c.failures}</strong>
                        <span>of {c.tests} tests fail first here ({pct(c.rate)})</span>
                      </div>
                      <div className="ds-tip-note">{FAMILY_HINT[family]}</div>
                      {c.failures > 0 && onOpen && <div className="ds-tip-note">Click to inspect these failures</div>}
                    </>
                  );
                  return (
                    <td key={stage}>
                      <button
                        type="button"
                        className={`ds-hm-cell${strength > 0.55 ? " ds-hm-strong" : ""}`}
                        // At most 70% of the stage colour, so the cell text keeps 4.5:1 contrast in both themes.
                        style={{
                          background:
                            c.tests && c.failures
                              ? `color-mix(in srgb, ${stageColor(stage)} ${Math.round(14 + strength * 56)}%, var(--surface))`
                              : undefined,
                        }}
                        disabled={!c.tests}
                        aria-label={description}
                        onClick={() => c.failures > 0 && onOpen?.(family, stage)}
                        onMouseMove={(event) => showTip(event, content)}
                        onMouseLeave={hideTip}
                        onFocus={(event) => showTip(event.currentTarget.getBoundingClientRect(), content)}
                        onBlur={hideTip}
                      >
                        {label}
                      </button>
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="ds-hm-key-note" aria-hidden="true">
        {STAGES.map((stage) => `${STAGE_LETTER[stage]} ${STAGE_NAME[stage].toLowerCase()}`).join(" · ")}
      </p>
      {tipNode}
    </div>
  );
}
