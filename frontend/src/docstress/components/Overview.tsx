import { STAGE_LABEL, pct, rateText } from "../format";
import { FAMILY_LABELS, STAGES, type Report, type Summary } from "../types";

function StageBar({ summary }: { summary: Summary }) {
  const total = summary.failures;
  if (!total) return <p className="ds-muted">No failures.</p>;
  return (
    <div>
      <div
        className="ds-stagebar"
        role="img"
        aria-label={STAGES.map((s) => `${STAGE_LABEL[s]} ${summary.failed_stage[s]}`).join(", ")}
      >
        {STAGES.filter((s) => summary.failed_stage[s] > 0).map((stage) => (
          <span
            key={stage}
            className={`ds-seg ds-stage-${stage}`}
            style={{ flexGrow: summary.failed_stage[stage] }}
            title={`${STAGE_LABEL[stage]}: ${summary.failed_stage[stage]} of ${total} failures`}
          />
        ))}
      </div>
      <ul className="ds-stagelegend">
        {STAGES.map((stage) => (
          <li key={stage}>
            <span className={`ds-swatch ds-stage-${stage}`} aria-hidden="true" />
            {STAGE_LABEL[stage]} <strong>{summary.failed_stage[stage]}</strong>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Pass rate per edit family with its 95% Wilson interval, on one shared 0–100% axis. */
function FamilyIntervals({ summaries }: { summaries: [string, Summary][] }) {
  return (
    <table className="ds-intervals">
      <caption className="ds-sr">Pass rate per edit family with 95% confidence intervals</caption>
      <thead>
        <tr>
          <th scope="col">Edit family</th>
          <th scope="col" className="ds-axis-head">
            <span>0%</span>
            <span>50%</span>
            <span>100%</span>
          </th>
          <th scope="col">Pass rate</th>
        </tr>
      </thead>
      <tbody>
        {summaries.map(([family, summary]) => {
          const { rate, ci95 } = summary.pass;
          return (
            <tr key={family}>
              <th scope="row">{FAMILY_LABELS[family] ?? family}</th>
              <td className="ds-interval-cell">
                {ci95 && rate !== null && (
                  <span className="ds-track" title={rateText(summary.pass)}>
                    <span
                      className="ds-whisker"
                      style={{ left: `${ci95[0] * 100}%`, width: `${(ci95[1] - ci95[0]) * 100}%` }}
                    />
                    <span className="ds-dot" style={{ left: `${rate * 100}%` }} />
                  </span>
                )}
              </td>
              <td className="ds-num">
                {pct(rate)} <span className="ds-muted">({summary.pass.k}/{summary.pass.n})</span>
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

const FAMILY_ORDER = Object.keys(FAMILY_LABELS);

/** The settings a target recorded about itself, in one line ("chunk_size 500 · top_k 3"). */
export function settingsLine(describe: Record<string, unknown>): string {
  const parts: string[] = [];
  const add = (key: string, value: unknown) => {
    if (value && typeof value === "object" && !Array.isArray(value)) {
      for (const [k, v] of Object.entries(value as Record<string, unknown>)) add(k, v);
    } else if (key !== "name") {
      parts.push(`${key.replaceAll("_", " ")} ${String(value)}`);
    }
  };
  add("", describe);
  return parts.join(" · ");
}

export function Overview({ report }: { report: Report }) {
  const names = Object.keys(report.targets);
  return (
    <section aria-labelledby="ds-overview-title">
      <h2 id="ds-overview-title">Targets</h2>
      <div className="ds-cards">
        {names.map((name) => {
          const target = report.targets[name]!;
          const overall = target.overall;
          const families = Object.entries(target.by_family).sort(
            ([a], [b]) => FAMILY_ORDER.indexOf(a) - FAMILY_ORDER.indexOf(b),
          );
          const edited = families.filter(([f]) => f !== "original");
          const flips = edited.reduce((n, [, s]) => n + s.flip.k, 0);
          const eligible = edited.reduce((n, [, s]) => n + s.flip.n, 0);
          return (
            <article key={name} className="ds-card" aria-label={`Target ${name}`}>
              <header>
                <h3>{name}</h3>
                {settingsLine(target.describe) && <p className="ds-muted">{settingsLine(target.describe)}</p>}
              </header>
              <dl className="ds-headline">
                <div>
                  <dt>Failures</dt>
                  <dd>
                    {overall.failures}
                    <span className="ds-muted"> / {overall.tests}</span>
                  </dd>
                </div>
                <div>
                  <dt>Flips</dt>
                  <dd title="Correct on the original documents, wrong after an edit">
                    {flips}
                    <span className="ds-muted"> / {eligible}</span>
                  </dd>
                </div>
              </dl>
              <h4>Where failures start</h4>
              <StageBar summary={overall} />
              {overall.upstream_unobservable > 0 && (
                <p className="ds-note">
                  {overall.upstream_unobservable} failures follow a stage this target does not expose; they
                  may have started earlier.
                </p>
              )}
              {overall.ambiguous_warned > 0 && (
                <p className="ds-note">
                  {overall.ambiguous_warned} answers stated both the current and the outdated value, with a
                  warning that the sources disagree.
                </p>
              )}
              <h4>Pass rate by edit</h4>
              <FamilyIntervals summaries={families} />
            </article>
          );
        })}
      </div>
      {report.comparisons.length > 0 && (
        <>
          <h3>Paired comparison</h3>
          <table className="ds-table">
            <thead>
              <tr>
                <th scope="col">Targets</th>
                <th scope="col" className="ds-num">Paired tests</th>
                <th scope="col" className="ds-num">Only first passed</th>
                <th scope="col" className="ds-num">Only second passed</th>
                <th scope="col" className="ds-num">Exact McNemar p</th>
              </tr>
            </thead>
            <tbody>
              {report.comparisons.map((c) => (
                <tr key={`${c.a}-${c.b}`}>
                  <th scope="row">
                    {c.a} vs {c.b}
                  </th>
                  <td className="ds-num">{c.paired_tests}</td>
                  <td className="ds-num">{c.only_a_passed}</td>
                  <td className="ds-num">{c.only_b_passed}</td>
                  <td className="ds-num">{c.mcnemar_p < 0.001 ? c.mcnemar_p.toExponential(1) : c.mcnemar_p.toFixed(3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </section>
  );
}
