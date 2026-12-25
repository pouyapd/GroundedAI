import { ArrowDown, ArrowUp, ArrowUpDown, Bug, Filter, Search, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { FactMatrix } from "../charts/FactMatrix";
import { SEVERITY_NAME, STAGE_LETTER, STAGE_NAME, familyName, settingName, stageColor, targetColor, targetLabel } from "../labels";
import { EDIT_FAMILIES, SEVERITIES, SEVERITY_TEXT, failuresOf, type FailureRecord } from "../metrics";
import { href, navigate } from "../state/router";
import { useWorkspace } from "../state/workspace";
import { STAGES } from "../types";
import { Badge, Card, EmptyState, Pagination, ScrollX, Segmented } from "../ui/ui";
import { NoRun, PageHeader, SourceBadge, runOptionLabel } from "./shared";

type SortKey = "id" | "target" | "family" | "stage" | "severity" | "fact";
const PAGE_SIZE = 20;

export function SeverityBadge({ severity }: { severity: FailureRecord["severity"] }) {
  return (
    <span className={`ds-sev ds-sev-${severity}`} title={SEVERITY_TEXT[severity]}>
      <span className="ds-sev-mark" aria-hidden="true" />
      {SEVERITY_NAME[severity]}
    </span>
  );
}

export function StageChip({ stage }: { stage: keyof typeof STAGE_NAME | null }) {
  if (!stage) return <span className="ds-muted">unobserved</span>;
  return (
    <span className="ds-stage-chip">
      <span className="ds-stage-key ds-stage-key-sm" style={{ background: stageColor(stage) }} aria-hidden="true">
        {STAGE_LETTER[stage]}
      </span>
      {STAGE_NAME[stage]}
    </span>
  );
}

export function filteredFailures(records: FailureRecord[], params: URLSearchParams): FailureRecord[] {
  const target = params.get("target");
  const family = params.get("family");
  const stage = params.get("stage");
  const sev = params.get("severity");
  const flips = params.get("flips") === "1";
  const q = (params.get("q") ?? "").trim().toLowerCase();
  return records.filter(({ id, row, severity }) => {
    if (target && row.target !== target) return false;
    if (family && row.family !== family) return false;
    if (stage && row.diagnosis.failed_stage !== stage) return false;
    if (sev && severity !== sev) return false;
    if (flips && !row.flipped) return false;
    if (q) {
      const text = `${id} ${row.question_text} ${row.fact} ${row.variant} ${row.observation.answer ?? ""} ${row.expectation.expected}`.toLowerCase();
      if (!text.includes(q)) return false;
    }
    return true;
  });
}

export function FailuresPage({ params }: { params: URLSearchParams }) {
  const ws = useWorkspace();
  const run = ws.getRun(params.get("run")) ?? ws.activeRun;
  const records = useMemo(() => (run ? failuresOf(run.report) : []), [run]);
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: "severity", dir: 1 });
  const [page, setPage] = useState(1);
  const [view, setView] = useState<"list" | "matrix">("list");
  const search = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState(params.get("q") ?? "");

  const filtered = useMemo(() => filteredFailures(records, params), [records, params]);
  const sorted = useMemo(() => {
    const order = (r: FailureRecord): string | number => {
      switch (sort.key) {
        case "severity":
          return SEVERITIES.indexOf(r.severity) * 1000 + Number(r.id.slice(2));
        case "target":
          return r.row.target;
        case "family":
          return `${EDIT_FAMILIES.indexOf(r.row.family as never)}${r.row.setting}`;
        case "stage":
          return STAGES.indexOf(r.row.diagnosis.failed_stage ?? "citation");
        case "fact":
          return r.row.fact;
        default:
          return Number(r.id.slice(2));
      }
    };
    return [...filtered].sort((a, b) => {
      const x = order(a);
      const y = order(b);
      return (x < y ? -1 : x > y ? 1 : Number(a.id.slice(2)) - Number(b.id.slice(2))) * sort.dir;
    });
  }, [filtered, sort]);

  const pages = Math.max(1, Math.ceil(sorted.length / PAGE_SIZE));
  const current = Math.min(page, pages);
  const shown = sorted.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE);

  // "/" focuses the search box.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const typing = event.target instanceof HTMLElement && ["INPUT", "SELECT", "TEXTAREA"].includes(event.target.tagName);
      if (event.key === "/" && !typing) {
        event.preventDefault();
        search.current?.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  function setParam(key: string, value: string | null) {
    const next: Record<string, string> = {};
    params.forEach((v, k) => (next[k] = v));
    if (value) next[key] = value;
    else delete next[key];
    setPage(1);
    navigate(["failures"], next, true);
  }

  if (!run) {
    return (
      <>
        <PageHeader title="Failure Explorer" />
        <NoRun />
      </>
    );
  }

  const targets = Object.keys(run.report.targets);
  const activeFilters = ["target", "family", "stage", "severity", "flips", "q"].filter((k) => params.get(k));

  function header(key: SortKey, label: string, className?: string) {
    const active = sort.key === key;
    const Icon = active ? (sort.dir === 1 ? ArrowUp : ArrowDown) : ArrowUpDown;
    return (
      <th scope="col" className={className} aria-sort={active ? (sort.dir === 1 ? "ascending" : "descending") : "none"}>
        <button type="button" className="ds-sort" onClick={() => setSort({ key, dir: active ? ((-sort.dir) as 1 | -1) : 1 })}>
          {label} <Icon size={12} aria-hidden="true" />
        </button>
      </th>
    );
  }

  return (
    <>
      <PageHeader
        title="Failure Explorer"
        lead="Every failing test, traced to the stage where it starts. Open one to see the answer, the passages, the pages before and after the edit, and to replay it."
        meta={
          <>
            <SourceBadge run={run} />
            <span className="ds-muted">
              {records.length} failures in {run.report.results.length} tests
            </span>
          </>
        }
      />

      <div className="ds-filters" role="search">
        <label className="ds-search">
          <Search size={14} aria-hidden="true" />
          <span className="ds-sr-only">Search failures</span>
          <input
            ref={search}
            type="search"
            placeholder="Search question, value, answer…  ( / )"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => event.key === "Enter" && setParam("q", query || null)}
            onBlur={() => query !== (params.get("q") ?? "") && setParam("q", query || null)}
          />
        </label>
        <label className="ds-select">
          <span>Run</span>
          <select value={run.id} onChange={(event) => setParam("run", event.target.value)}>
            {ws.runs.filter((r) => r.report.suite.id === run.report.suite.id).map((r) => (
              <option key={r.id} value={r.id}>
                {runOptionLabel(r)}
              </option>
            ))}
          </select>
        </label>
        <label className="ds-select">
          <span>Target</span>
          <select value={params.get("target") ?? ""} onChange={(event) => setParam("target", event.target.value || null)}>
            <option value="">All targets</option>
            {targets.map((t) => (
              <option key={t} value={t}>
                {targetLabel(t)}
              </option>
            ))}
          </select>
        </label>
        <label className="ds-select">
          <span>Edit</span>
          <select value={params.get("family") ?? ""} onChange={(event) => setParam("family", event.target.value || null)}>
            <option value="">All edits</option>
            {["original", ...EDIT_FAMILIES].map((f) => (
              <option key={f} value={f}>
                {familyName(f)}
              </option>
            ))}
          </select>
        </label>
        <label className="ds-select">
          <span>Stage</span>
          <select value={params.get("stage") ?? ""} onChange={(event) => setParam("stage", event.target.value || null)}>
            <option value="">All stages</option>
            {STAGES.map((s) => (
              <option key={s} value={s}>
                {STAGE_NAME[s]}
              </option>
            ))}
          </select>
        </label>
        <label className="ds-select">
          <span>Severity</span>
          <select value={params.get("severity") ?? ""} onChange={(event) => setParam("severity", event.target.value || null)}>
            <option value="">All severities</option>
            {SEVERITIES.map((s) => (
              <option key={s} value={s}>
                {SEVERITY_NAME[s]}
              </option>
            ))}
          </select>
        </label>
        <label className="ds-toggle">
          <input type="checkbox" checked={params.get("flips") === "1"} onChange={(event) => setParam("flips", event.target.checked ? "1" : null)} />
          <span>Flips only</span>
        </label>
        {activeFilters.length > 0 && (
          <button
            type="button"
            className="ds-btn ds-btn-ghost ds-btn-sm"
            onClick={() => {
              setQuery("");
              setPage(1);
              navigate(["failures"], { run: params.get("run") }, true);
            }}
          >
            <X size={14} aria-hidden="true" /> Clear filters
          </button>
        )}
      </div>

      <Card
        pad={false}
        title={`${filtered.length} failure${filtered.length === 1 ? "" : "s"}`}
        subtitle={activeFilters.length ? `Filtered from ${records.length}` : "All failures of this run"}
        actions={
          <Segmented
            label="View"
            value={view}
            options={[
              { value: "list", label: "List" },
              { value: "matrix", label: "Fact × edit matrix" },
            ]}
            onChange={setView}
          />
        }
      >
        {view === "matrix" ? (
          <div className="ds-card-inner">
            <label className="ds-select ds-mb-2">
              <span>Target</span>
              <select value={params.get("target") ?? targets.find((t) => !t.startsWith("reference")) ?? targets[0]} onChange={(event) => setParam("target", event.target.value)}>
                {targets.map((t) => (
                  <option key={t} value={t}>
                    {targetLabel(t)}
                  </option>
                ))}
              </select>
            </label>
            <FactMatrix
              report={run.report}
              target={params.get("target") ?? targets.find((t) => !t.startsWith("reference")) ?? targets[0]!}
              onOpen={(key) => {
                const record = records.find((r) => r.row.key === key);
                if (record) navigate(["failures", run.id, record.id]);
              }}
            />
          </div>
        ) : filtered.length === 0 ? (
          <EmptyState icon={records.length ? Filter : Bug} title={records.length ? "No failure matches these filters" : "No failures in this run"}>
            <p>{records.length ? "Clear a filter to see more." : "Every test passed."}</p>
          </EmptyState>
        ) : (
          <>
            <ScrollX label="List of failures">
              <table className="ds-table ds-table-hover">
                <thead>
                  <tr>
                    {header("id", "ID")}
                    {header("severity", "Severity")}
                    {header("target", "Target")}
                    {header("fact", "Question")}
                    {header("family", "Edit")}
                    {header("stage", "Fails at")}
                    <th scope="col">Verdict</th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((record) => {
                    const { row } = record;
                    return (
                      <tr key={record.id} className="ds-row-link" onClick={() => navigate(["failures", run.id, record.id], Object.fromEntries(params))}>
                        <td>
                          <a href={href(["failures", run.id, record.id], Object.fromEntries(params))} className="ds-mono ds-nowrap" onClick={(event) => event.stopPropagation()}>
                            {record.id}
                          </a>
                        </td>
                        <td>
                          <SeverityBadge severity={record.severity} />
                        </td>
                        <td>
                          <span className="ds-nowrap">
                            <span className="ds-dot" style={{ background: targetColor(row.target) }} aria-hidden="true" /> {targetLabel(row.target)}
                          </span>
                        </td>
                        <td className="ds-cell-question">
                          <span className="ds-truncate">{row.question_text}</span>
                          <span className="ds-muted ds-small">{run.report.suite.facts[row.fact]?.label}</span>
                        </td>
                        <td>
                          <span className="ds-block">{familyName(row.family)}</span>
                          <span className="ds-muted ds-small">{settingName(row.setting)}</span>
                        </td>
                        <td>
                          <StageChip stage={row.diagnosis.failed_stage} />
                        </td>
                        <td>
                          <span className="ds-verdict">{row.diagnosis.verdict}</span>
                          {row.flipped && <Badge tone="warn">flip</Badge>}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </ScrollX>
            <Pagination
              page={current}
              pages={pages}
              onPage={setPage}
              total={sorted.length}
              from={(current - 1) * PAGE_SIZE + 1}
              to={Math.min(sorted.length, current * PAGE_SIZE)}
            />
          </>
        )}
      </Card>
      <p className="ds-note">
        Severity is a triage rule of this interface, not part of the DocStress verdict: critical = {SEVERITY_TEXT.critical.toLowerCase()}; high ={" "}
        {SEVERITY_TEXT.high.toLowerCase()}; medium = {SEVERITY_TEXT.medium.toLowerCase()}; low = {SEVERITY_TEXT.low.toLowerCase()}.
      </p>
    </>
  );
}
