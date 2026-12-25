/** Horizontal bars with direct labels: one panel per metric, one bar per target. */
import { pct } from "../format";
import { STAGE_LETTER, STAGE_NAME, stageColor, targetColor, targetLabel } from "../labels";
import type { TargetMetrics } from "../metrics";
import { STAGES, type Rate } from "../types";
import { ChartTable, Legend, ciLabel, rateLabel, useTip } from "./common";

export interface MetricPanel {
  title: string;
  hint: string;
  kind: "rate" | "count";
  value: (m: TargetMetrics) => { value: number | null; rate?: Rate; detail: string };
  /** For a rate where lower is better (failure, flip rates). */
  lowerIsBetter?: boolean;
}

export function MetricBars({ metrics, panels }: { metrics: TargetMetrics[]; panels: MetricPanel[] }) {
  const { frame: tipFrame, show: showTip, hide: hideTip, node: tipNode } = useTip();
  return (
    <div className="ds-chart-frame" ref={tipFrame}>
      <Legend items={metrics.map((m) => ({ label: targetLabel(m.target), color: targetColor(m.target) }))} />
      <div className="ds-panels">
        {panels.map((panel) => {
          const values = metrics.map((m) => ({ m, ...panel.value(m) }));
          const max = panel.kind === "rate" ? 1 : Math.max(1, ...values.map((v) => v.value ?? 0));
          return (
            <figure key={panel.title} className="ds-panel">
              <figcaption>
                <span className="ds-panel-title">{panel.title}</span>
                <span className="ds-panel-hint">{panel.hint}</span>
              </figcaption>
              {values.map(({ m, value, rate, detail }) => {
                const text = value === null ? "–" : panel.kind === "rate" ? pct(value) : String(value);
                const content = (
                  <>
                    <div className="ds-tip-title">{targetLabel(m.target)}</div>
                    <div className="ds-tip-row">
                      <span className="ds-tip-key" style={{ background: targetColor(m.target) }} aria-hidden="true" />
                      <strong>{text}</strong>
                      <span>{panel.title.toLowerCase()}</span>
                    </div>
                    <div className="ds-tip-note">{detail}</div>
                    {rate && <div className="ds-tip-note">{ciLabel(rate)}</div>}
                  </>
                );
                return (
                  <div
                    key={m.target}
                    className="ds-bar-row ds-bar-row-labelled"
                    tabIndex={0}
                    aria-label={`${targetLabel(m.target)}: ${text}. ${detail}`}
                    onMouseMove={(event) => showTip(event, content)}
                    onMouseLeave={hideTip}
                    onFocus={(event) => showTip(event.currentTarget.getBoundingClientRect(), content)}
                    onBlur={hideTip}
                  >
                    <span className="ds-bar-label">{targetLabel(m.target)}</span>
                    <span className="ds-bar-track">
                      {rate?.ci95 && panel.kind === "rate" && (
                        <span
                          className="ds-bar-ci"
                          style={{ left: `${rate.ci95[0] * 100}%`, width: `${(rate.ci95[1] - rate.ci95[0]) * 100}%` }}
                          aria-hidden="true"
                        />
                      )}
                      <span
                        className="ds-bar"
                        style={{ width: `${((value ?? 0) / max) * 100}%`, background: targetColor(m.target) }}
                      />
                    </span>
                    <span className="ds-bar-value">{text}</span>
                  </div>
                );
              })}
            </figure>
          );
        })}
      </div>
      <ChartTable
        caption="Comparison of targets"
        head={["Target", ...panels.map((p) => p.title)]}
        rows={metrics.map((m) => [
          targetLabel(m.target),
          ...panels.map((p) => {
            const v = p.value(m);
            return v.value === null ? "–" : p.kind === "rate" ? pct(v.value) : String(v.value);
          }),
        ])}
      />
      {tipNode}
    </div>
  );
}

/** Where failures start, per target: one stacked bar per target, segments by stage. */
export function StageStack({ metrics }: { metrics: TargetMetrics[] }) {
  const { frame: tipFrame, show: showTip, hide: hideTip, node: tipNode } = useTip();
  const max = Math.max(1, ...metrics.map((m) => m.failures));
  return (
    <div className="ds-chart-frame" ref={tipFrame}>
      <Legend items={STAGES.map((s) => ({ label: STAGE_NAME[s], color: stageColor(s) }))} />
      <div className="ds-stack-rows">
        {metrics.map((m) => (
          <div key={m.target} className="ds-stack-row">
            <span className="ds-stack-label">
              <span className="ds-dot" style={{ background: targetColor(m.target) }} aria-hidden="true" />
              {targetLabel(m.target)}
            </span>
            <span className="ds-stack-track">
              {m.failures === 0 && <span className="ds-muted ds-small">No failures</span>}
              {STAGES.map((stage) => {
                const n = m.failedAt[stage];
                if (!n) return null;
                const content = (
                  <>
                    <div className="ds-tip-title">
                      {targetLabel(m.target)} · {STAGE_NAME[stage]}
                    </div>
                    <div className="ds-tip-row">
                      <strong>{n}</strong>
                      <span>
                        of {m.failures} failures start at {STAGE_NAME[stage].toLowerCase()} ({pct(n / m.failures)})
                      </span>
                    </div>
                  </>
                );
                return (
                  <span
                    key={stage}
                    className="ds-stack-seg"
                    role="img"
                    tabIndex={0}
                    style={{ width: `${(n / max) * 100}%`, background: stageColor(stage) }}
                    aria-label={`${targetLabel(m.target)}: ${n} failures start at ${STAGE_NAME[stage]}`}
                    onMouseMove={(event) => showTip(event, content)}
                    onMouseLeave={hideTip}
                    onFocus={(event) => showTip(event.currentTarget.getBoundingClientRect(), content)}
                    onBlur={hideTip}
                  >
                    <span className="ds-stack-seg-text" aria-hidden="true">{`${STAGE_LETTER[stage]} ${n}`}</span>
                  </span>
                );
              })}
            </span>
            <span className="ds-stack-total">{m.failures}</span>
          </div>
        ))}
      </div>
      <ChartTable
        caption="Failures by the stage where they start"
        head={["Target", ...STAGES.map((s) => STAGE_NAME[s]), "Total"]}
        rows={metrics.map((m) => [targetLabel(m.target), ...STAGES.map((s) => m.failedAt[s]), m.failures])}
      />
      {tipNode}
    </div>
  );
}

/** Success of each pipeline stage for one target (pass / (pass + fail)), with hidden stages noted. */
export function StageSuccessBars({ metrics }: { metrics: TargetMetrics }) {
  const { frame: tipFrame, show: showTip, hide: hideTip, node: tipNode } = useTip();
  return (
    <div className="ds-chart-frame" ref={tipFrame}>
      <div className="ds-stage-success">
        {metrics.stages.map((s) => {
          const observed = s.passed + s.failed;
          const content = (
            <>
              <div className="ds-tip-title">{STAGE_NAME[s.stage]}</div>
              <div className="ds-tip-row">
                <strong>{rateLabel(s.rate)}</strong>
                <span>passed</span>
              </div>
              <div className="ds-tip-note">{ciLabel(s.rate)}</div>
              {s.hidden > 0 && <div className="ds-tip-note">{s.hidden} tests: not exposed by the target</div>}
              {s.latent > 0 && <div className="ds-tip-note">{s.latent} failed although the answer was right (latent)</div>}
            </>
          );
          return (
            <div
              key={s.stage}
              className="ds-bar-row ds-bar-row-labelled"
              tabIndex={0}
              aria-label={`${STAGE_NAME[s.stage]}: ${observed ? rateLabel(s.rate) : "not exposed"}`}
              onMouseMove={(event) => showTip(event, content)}
              onMouseLeave={hideTip}
              onFocus={(event) => showTip(event.currentTarget.getBoundingClientRect(), content)}
              onBlur={hideTip}
            >
              <span className="ds-bar-label">
                <span className="ds-stage-key ds-stage-key-sm" style={{ background: stageColor(s.stage) }} aria-hidden="true">
                  {STAGE_LETTER[s.stage]}
                </span>
                {STAGE_NAME[s.stage]}
              </span>
              <span className="ds-bar-track">
                <span className="ds-bar" style={{ width: `${(s.rate.rate ?? 0) * 100}%`, background: stageColor(s.stage) }} />
              </span>
              <span className="ds-bar-value">{observed ? pct(s.rate.rate) : "not exposed"}</span>
            </div>
          );
        })}
      </div>
      {tipNode}
    </div>
  );
}
