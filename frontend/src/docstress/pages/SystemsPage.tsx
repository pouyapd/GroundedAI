import { CheckCircle2, CircleAlert, Cpu, Globe, ShieldCheck } from "lucide-react";
import { useState, type FormEvent } from "react";

import { checkTargetUrl, type HttpCheckResult, type TargetInfo } from "../backend";
import { pct } from "../format";
import { STAGE_NAME, targetColor, targetLabel } from "../labels";
import { targetMetrics } from "../metrics";
import { useWorkspace } from "../state/workspace";
import { STAGES } from "../types";
import { Badge, Button, Card, EmptyState, ScrollX, SkeletonCards } from "../ui/ui";
import { PageHeader } from "./shared";

const GROUPS: { kind: TargetInfo["kind"][]; title: string; lead: string }[] = [
  { kind: ["system", "baseline"], title: "Systems under test", lead: "Built-in pipelines that run inside DocStress." },
  { kind: ["control"], title: "Controls", lead: "They answer from the ground truth: a failing control means a test is wrong." },
  { kind: ["planted"], title: "Planted bugs", lead: "The baseline with one known bug each, to validate that DocStress finds it at the right stage." },
];

const WHERE: Record<string, string> = { cli: "command line", local: "local app", browser: "this browser" };

function TargetCard({ target }: { target: TargetInfo }) {
  const ws = useWorkspace();
  const report = ws.activeRun?.report;
  const m = report?.targets[target.name] ? targetMetrics(report, target.name) : null;
  return (
    <Card as="article" className="ds-target-card">
      <header className="ds-target-head">
        <span className="ds-target-icon" style={{ color: targetColor(target.name) }} aria-hidden="true">
          <Cpu size={18} />
        </span>
        <div>
          <h3>{target.label}</h3>
          <code className="ds-muted">{target.name}</code>
        </div>
        <Badge tone="outline">{target.kind}</Badge>
      </header>
      <p className="ds-muted">{target.detail}</p>
      <div className="ds-kv">
        <span>Stages exposed</span>
        <span className="ds-chip-row">
          {STAGES.map((s) => (
            <Badge key={s} tone={target.stages.includes(s) ? "neutral" : "outline"} title={target.stages.includes(s) ? "Checked" : "Not exposed: reported as unobservable"}>
              {target.stages.includes(s) ? "" : "✕ "}
              {STAGE_NAME[s]}
            </Badge>
          ))}
        </span>
      </div>
      <div className="ds-kv">
        <span>Runs in</span>
        <span>{target.runs_in.map((r) => WHERE[r]).join(", ")}</span>
      </div>
      <div className="ds-kv">
        <span>In the shown run</span>
        <span>{m ? `${pct(m.pass.rate)} of ${m.tests} tests passed · ${m.regressions} flips` : "not in this run"}</span>
      </div>
    </Card>
  );
}

export function SystemsPage() {
  const ws = useWorkspace();
  const { catalog, catalogState } = ws;
  const http = catalog?.targets.find((t) => t.name === "http");

  return (
    <>
      <PageHeader
        title="AI Systems"
        lead="The targets DocStress can test. Each gets a fresh, empty instance for every edited variant, so no index is reused between tests."
      />
      {catalogState === "loading" && <SkeletonCards count={3} />}
      {catalog &&
        GROUPS.map((group) => {
          const targets = catalog.targets.filter((t) => group.kind.includes(t.kind));
          if (!targets.length) return null;
          return (
            <section key={group.title} className="ds-section" aria-labelledby={`grp-${group.title}`}>
              <h2 id={`grp-${group.title}`} className="ds-section-title">
                {group.title}
              </h2>
              <p className="ds-muted ds-mb-2">{group.lead}</p>
              <div className="ds-grid ds-grid-3">
                {targets.map((t) => (
                  <TargetCard key={t.name} target={t} />
                ))}
              </div>
            </section>
          );
        })}
      <section className="ds-section" aria-labelledby="grp-http">
        <h2 id="grp-http" className="ds-section-title">
          External system over HTTP
        </h2>
        <p className="ds-muted ds-mb-2">{http?.detail ?? "Your own system behind four JSON endpoints."}</p>
        <div className="ds-grid ds-grid-2">
          <HttpConfig />
          <Card title="Protocol" subtitle="Implement these four calls on a test instance of your system">
            <ScrollX label="Protocol table">
              <table className="ds-table ds-table-compact">
                <thead>
                  <tr>
                    <th scope="col">Call</th>
                    <th scope="col">Body</th>
                    <th scope="col">Response</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <th scope="row">
                      <code>POST /reset</code>
                    </th>
                    <td>none</td>
                    <td>2xx; start from an empty collection</td>
                  </tr>
                  <tr>
                    <th scope="row">
                      <code>POST /documents</code>
                    </th>
                    <td>
                      <code>{"{filename, title, pdf_base64}"}</code>
                    </td>
                    <td>2xx</td>
                  </tr>
                  <tr>
                    <th scope="row">
                      <code>POST /ask</code>
                    </th>
                    <td>
                      <code>{"{question}"}</code>
                    </td>
                    <td>
                      <code>{"{answer, abstained}"}</code>, optional <code>passages</code>, <code>citations</code>, <code>warned</code>
                    </td>
                  </tr>
                  <tr>
                    <th scope="row">
                      <code>GET /extracted</code>
                    </th>
                    <td>none</td>
                    <td>
                      optional: <code>{"{filename: [page text]}"}</code>; 404 = not exposed
                    </td>
                  </tr>
                </tbody>
              </table>
            </ScrollX>
            <p className="ds-note">
              Fields you leave out make their stage “not exposed”. <code>docstress serve --target naive</code> is a working example.
            </p>
          </Card>
        </div>
      </section>
    </>
  );
}

function HttpConfig() {
  const ws = useWorkspace();
  const [value, setValue] = useState(ws.httpUrl);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<HttpCheckResult | null>(null);
  const [checking, setChecking] = useState(false);

  async function check(event: FormEvent) {
    event.preventDefault();
    setResult(null);
    const parsed = checkTargetUrl(value);
    if ("error" in parsed) {
      setError(parsed.error);
      return;
    }
    setError(null);
    ws.setHttpUrl(parsed.url);
    if (!ws.backend) return;
    setChecking(true);
    try {
      setResult(await ws.backend.checkHttp(parsed.url));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setChecking(false);
    }
  }

  return (
    <Card title="Connection" subtitle={ws.mode === "local" ? "Checked by the local server" : "Checked from this page"}>
      <form onSubmit={check} className="ds-form">
        <label className="ds-field">
          <span>Base URL of your test instance</span>
          <input
            type="url"
            inputMode="url"
            autoComplete="off"
            spellCheck={false}
            placeholder="http://127.0.0.1:8765"
            value={value}
            onChange={(event) => setValue(event.target.value)}
            aria-invalid={error ? true : undefined}
            aria-describedby="http-help"
          />
        </label>
        <p id="http-help" className="ds-muted ds-small">
          The check calls only <code>GET /extracted</code>; it never resets or uploads. A run calls <code>/reset</code> before every
          variant, so never point DocStress at a production service.
        </p>
        <div className="ds-row ds-gap-1">
          <Button type="submit" variant="primary" icon={Globe} loading={checking} disabled={checking || !value.trim()}>
            Check connection
          </Button>
          {ws.httpUrl && (
            <Button
              variant="ghost"
              onClick={() => {
                ws.setHttpUrl("");
                setValue("");
                setResult(null);
              }}
            >
              Forget URL
            </Button>
          )}
        </div>
      </form>
      {error && (
        <p className="ds-callout ds-callout-bad" role="alert">
          <CircleAlert size={16} aria-hidden="true" /> {error}
        </p>
      )}
      {result && (
        <p className={`ds-callout ${result.reachable ? "ds-callout-good" : "ds-callout-bad"}`} role="status">
          {result.reachable ? <CheckCircle2 size={16} aria-hidden="true" /> : <CircleAlert size={16} aria-hidden="true" />}
          <span>
            {result.detail}
            {result.status !== null ? ` (HTTP ${result.status})` : ""}
          </span>
        </p>
      )}
      <div className="ds-callout ds-callout-info">
        <ShieldCheck size={16} aria-hidden="true" />
        <span>
          DocStress sends no API keys and has no field for them. URLs with credentials are refused. The URL is kept only for this
          tab (session storage).
        </span>
      </div>
      {ws.mode === "browser" ? (
        <EmptyState icon={Globe} title="Runs need the local app">
          <p>
            Python in the browser cannot open network connections, so HTTP targets run from <code>docstress ui</code> or{" "}
            <code>docstress run --target http --url …</code>.
          </p>
        </EmptyState>
      ) : ws.mode === "local" ? (
        <p className="ds-note">
          {ws.httpUrl ? `Saved for this session: ${ws.httpUrl}. Choose “${targetLabel("http")}” on the Test Runs page.` : "Check a URL to use it in a run."}
        </p>
      ) : null}
    </Card>
  );
}
