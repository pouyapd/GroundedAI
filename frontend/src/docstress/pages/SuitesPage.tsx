import { ArrowLeft, FileText, Layers, Play } from "lucide-react";
import { Fragment } from "react";

import type { SuiteInfo, SuiteSource } from "../backend";
import { familyName, targetLabel } from "../labels";
import { EDIT_FAMILIES } from "../metrics";
import { href, navigate } from "../state/router";
import { useWorkspace } from "../state/workspace";
import { Badge, Card, EmptyState, SkeletonCards } from "../ui/ui";
import { PageHeader, SyntheticBadge, formatWhen, plannedTests } from "./shared";

function lastRun(runs: ReturnType<typeof useWorkspace>["runs"], suiteId: string) {
  return runs.filter((r) => r.report.suite.id === suiteId).sort((a, b) => (b.createdAt ?? "").localeCompare(a.createdAt ?? ""))[0] ?? null;
}

export function SuitesPage({ suiteId }: { suiteId?: string }) {
  const ws = useWorkspace();
  const { catalog, catalogState } = ws;

  if (suiteId) return <SuiteDetail suiteId={suiteId} />;

  return (
    <>
      <PageHeader
        title="Test Suites"
        lead="A suite is a set of documents in which every fact a question asks about appears exactly once, so the right answer after every edit is known."
      />
      {catalogState === "loading" ? (
        <SkeletonCards count={2} />
      ) : !catalog ? (
        <Card>
          <EmptyState icon={Layers} title="The suite catalog is not available">
            <p>It ships with the browser build and comes from the local server in `docstress ui`.</p>
          </EmptyState>
        </Card>
      ) : (
        <div className="ds-grid ds-grid-2">
          {catalog.suites.map((suite) => (
            <SuiteCard key={suite.id} suite={suite} />
          ))}
        </div>
      )}
      <p className="ds-note">
        Only suites written for DocStress are listed. Protected evaluation datasets are never bundled with DocStress or this page.
      </p>
    </>
  );
}

function SuiteCard({ suite }: { suite: SuiteInfo }) {
  const ws = useWorkspace();
  const last = lastRun(ws.runs, suite.id);
  const variants = Object.values(suite.variants).reduce((a, b) => a + b, 0);
  const tests = plannedTests(suite, { suite: suite.id, targets: ["x"] });
  const targets = (ws.catalog?.targets ?? []).filter((t) => t.runs_in.includes(ws.mode === "viewer" ? "cli" : ws.mode));
  return (
    <Card as="article" title={suite.title} subtitle={suite.id} actions={<SyntheticBadge />}>
      <p className="ds-muted">{suite.description}</p>
      <dl className="ds-stats">
        <div>
          <dt>Documents</dt>
          <dd>{suite.documents.length}</dd>
        </div>
        <div>
          <dt>Facts</dt>
          <dd>{suite.facts.length}</dd>
        </div>
        <div>
          <dt>Edited variants</dt>
          <dd>{variants}</dd>
        </div>
        <div>
          <dt>Test cases per target</dt>
          <dd>{tests ?? "–"}</dd>
        </div>
      </dl>
      <div className="ds-kv">
        <span>Edit families</span>
        <span className="ds-chip-row">
          {EDIT_FAMILIES.map((f) => (
            <Badge key={f} tone="neutral">
              {familyName(f)} · {suite.variants[f] ?? 0}
            </Badge>
          ))}
        </span>
      </div>
      <div className="ds-kv">
        <span>Runs on</span>
        <span>{targets.map((t) => targetLabel(t.name)).join(", ")}</span>
      </div>
      <div className="ds-kv">
        <span>Dataset</span>
        <span>Synthetic: fictional documents written for DocStress (no real or protected data)</span>
      </div>
      <div className="ds-kv">
        <span>Last run</span>
        <span>{last ? `${last.source === "sample" ? "Sample run (precomputed)" : formatWhen(last.createdAt)}` : "Not run yet"}</span>
      </div>
      <div className="ds-row ds-wrap ds-gap-1 ds-mt-2">
        <a className="ds-btn ds-btn-secondary ds-btn-md" href={href(["suites", suite.id])}>
          <FileText size={16} aria-hidden="true" /> Inspect contents
        </a>
        {ws.backend && (
          <button
            type="button"
            className="ds-btn ds-btn-primary ds-btn-md"
            onClick={() => {
              ws.setSuiteId(suite.id);
              navigate(["runs"]);
            }}
          >
            <Play size={16} aria-hidden="true" /> Run this suite
          </button>
        )}
      </div>
    </Card>
  );
}

function renderBlock(text: string, source: SuiteSource) {
  const parts = text.split(/(\{fact:[a-z0-9_]+\})/g);
  return parts.map((part, i) => {
    const match = /^\{fact:([a-z0-9_]+)\}$/.exec(part);
    if (!match) return <Fragment key={i}>{part}</Fragment>;
    const fact = source.facts.find((f) => f.id === match[1]);
    return (
      <mark key={i} className="ds-mark-fact" title={fact ? `${fact.label}: ${fact.value.number} ${fact.value.unit}, alternative ${fact.alternative.number} ${fact.alternative.unit}` : part}>
        {fact ? `${fact.value.number} ${fact.value.unit}` : part}
      </mark>
    );
  });
}

type Quantity = { number: number; unit: string };

/** The catalog's display form of a value ("40 °C"), and the alternative in the same form. */
function shownValue(suite: SuiteInfo, id: string, v: Quantity): string {
  return suite.facts.find((x) => x.id === id)?.value ?? `${v.number} ${v.unit}`;
}

function shownAlternative(suite: SuiteInfo, id: string, v: Quantity, alt: Quantity): string {
  const text = suite.facts.find((x) => x.id === id)?.value;
  return text && text.includes(String(v.number)) ? text.replace(String(v.number), String(alt.number)) : `${alt.number} ${alt.unit}`;
}

function SuiteDetail({ suiteId }: { suiteId: string }) {
  const ws = useWorkspace();
  const suite = ws.catalog?.suites.find((s) => s.id === suiteId);
  if (!suite) {
    return (
      <>
        <PageHeader title="Suite" />
        <EmptyState icon={Layers} title={ws.catalogState === "loading" ? "Loading…" : `No suite ${suiteId}`} />
      </>
    );
  }
  const source = suite.source;
  return (
    <>
      <a className="ds-link ds-mb-2 ds-inline-block" href={href(["suites"])}>
        <ArrowLeft size={14} aria-hidden="true" /> All suites
      </a>
      <PageHeader title={suite.title} lead={suite.description} meta={<SyntheticBadge />} />
      <div className="ds-grid ds-grid-2-1">
        <div className="ds-stack">
          {source.documents.map((doc) => (
            <Card key={doc.id} title={doc.title} subtitle={doc.filename}>
              <div className="ds-doc">
                {doc.blocks.map((block, i) =>
                  block.kind === "heading" ? (
                    <h3 key={i} className="ds-doc-h">
                      {block.text}
                    </h3>
                  ) : block.kind === "table" ? (
                    <table key={i} className="ds-doc-table">
                      <tbody>
                        {block.rows?.map((row, j) => (
                          <tr key={j}>
                            {row.map((cell, k) => (
                              <td key={k}>{renderBlock(cell, source)}</td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  ) : (
                    <p key={i}>{renderBlock(block.text ?? "", source)}</p>
                  ),
                )}
              </div>
            </Card>
          ))}
        </div>
        <div className="ds-stack">
          <Card title="Facts" subtitle="Highlighted in the documents; the alternative is used by the value-change and stale-edition edits" pad={false}>
            <div className="ds-scroll-x">
              <table className="ds-table ds-table-compact">
                <thead>
                  <tr>
                    <th scope="col">Fact</th>
                    <th scope="col">Value</th>
                    <th scope="col">Alternative</th>
                    <th scope="col" className="ds-num">
                      Variants
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {source.facts.map((f) => (
                    <tr key={f.id}>
                      <th scope="row">{f.label}</th>
                      <td className="ds-nowrap">{shownValue(suite, f.id, f.value)}</td>
                      <td className="ds-muted ds-nowrap">{shownAlternative(suite, f.id, f.value, f.alternative)}</td>
                      <td className="ds-num">{Object.values(suite.variants_by_fact[f.id] ?? {}).reduce((a, b) => a + b, 0)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
          <Card title="Questions" subtitle="With the paraphrases the question-paraphrase edit uses">
            <ol className="ds-questions">
              {source.questions.map((q) => (
                <li key={q.id}>
                  <strong>{q.text}</strong>
                  {q.paraphrases?.map((p) => (
                    <span key={p} className="ds-block ds-muted ds-small">
                      {p}
                    </span>
                  ))}
                </li>
              ))}
            </ol>
          </Card>
        </div>
      </div>
    </>
  );
}
