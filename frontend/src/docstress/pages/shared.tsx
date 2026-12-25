import { FileX2, FlaskConical, HardDrive, Monitor, Sparkles } from "lucide-react";
import type { ReactNode } from "react";

import type { RunRequest, SuiteInfo } from "../backend";
import { href } from "../state/router";
import type { RunEntry } from "../state/workspace";
import type { Report } from "../types";
import { Badge, EmptyState } from "../ui/ui";

/** The one-click demo run: fast, and it shows the two most telling edit families. */
export const QUICK_RUN: RunRequest = {
  suite: "arden_hx200",
  targets: ["grounded", "naive", "reference"],
  families: ["boundary_shift", "superseded_edition"],
  facts: ["service_interval", "max_ambient", "weight"],
};

/** The quick run for a suite: page breaks and stale editions on three of its facts. */
export function quickRunFor(suite: SuiteInfo | undefined): RunRequest {
  if (!suite || suite.id === QUICK_RUN.suite) return QUICK_RUN;
  const asked = [...new Set(suite.source.questions.map((q) => q.fact))];
  return { ...QUICK_RUN, suite: suite.id, facts: asked.slice(0, 3) };
}

/** Runs that ran the same tests (same suite, same variants), so their rates can be compared. */
export function samePlan(a: Report, b: Report): boolean {
  if (a.suite.id !== b.suite.id || a.variants.length !== b.variants.length) return false;
  const ids = new Set(a.variants.map((v) => v.id));
  return b.variants.every((v) => ids.has(v.id));
}

/** Variants a request would generate (from the catalog's counts), plus the original. */
export function plannedVariants(suite: SuiteInfo | undefined, families: string[], facts: string[]): number | null {
  if (!suite) return null;
  const chosenFacts = facts.length ? facts : Object.keys(suite.variants_by_fact);
  let total = 0;
  for (const fact of chosenFacts) {
    const counts = suite.variants_by_fact[fact] ?? {};
    for (const family of families) total += counts[family] ?? 0;
  }
  return total;
}

/** Tests a request would run: questions on the original documents plus one per variant, per target. */
export function plannedTests(suite: SuiteInfo | undefined, request: RunRequest): number | null {
  if (!suite) return null;
  const variants = plannedVariants(suite, request.families ?? Object.keys(suite.variants), request.facts ?? []);
  if (variants === null) return null;
  const questions = request.facts?.length
    ? suite.source.questions.filter((q) => request.facts!.includes(q.fact)).length
    : suite.questions;
  return (variants + questions) * request.targets.length;
}

export function SourceBadge({ run }: { run: RunEntry }) {
  if (run.source === "sample")
    return (
      <Badge tone="accent" title="Computed with `docstress run` when this page was built; run it yourself to check">
        <Sparkles size={12} aria-hidden="true" /> Sample run · precomputed
      </Badge>
    );
  if (run.source === "browser")
    return (
      <Badge tone="info">
        <FlaskConical size={12} aria-hidden="true" /> Run in this browser
      </Badge>
    );
  if (run.source === "local")
    return (
      <Badge tone="info">
        <Monitor size={12} aria-hidden="true" /> Local run
      </Badge>
    );
  return (
    <Badge tone="neutral">
      <HardDrive size={12} aria-hidden="true" /> Opened file
    </Badge>
  );
}

export function SyntheticBadge() {
  return (
    <Badge tone="outline" title="Fictional documents written for DocStress; the results are measured, not invented">
      Synthetic suite
    </Badge>
  );
}

export function NoRun({ children }: { children?: ReactNode }) {
  return (
    <EmptyState icon={FileX2} title="No report to show yet" action={<a className="ds-btn ds-btn-primary ds-btn-md" href={href(["runs"])}>Start a run</a>}>
      {children ?? <p>Run a test suite, or open a saved report from the Reports page.</p>}
    </EmptyState>
  );
}

export function PageHeader({ title, lead, actions, meta }: { title: string; lead?: ReactNode; actions?: ReactNode; meta?: ReactNode }) {
  return (
    <header className="ds-page-head">
      <div>
        <h1>{title}</h1>
        {lead && <p className="ds-lead">{lead}</p>}
        {meta && <div className="ds-page-meta">{meta}</div>}
      </div>
      {actions && <div className="ds-page-actions">{actions}</div>}
    </header>
  );
}

/** How a run is named in run selectors: label and time, with the date unless it is today. */
export function runOptionLabel(run: RunEntry, now: Date = new Date()): string {
  if (run.source === "sample") return "Sample run";
  if (!run.createdAt) return run.label;
  const date = new Date(run.createdAt);
  const today = date.toDateString() === now.toDateString();
  const when = date.toLocaleString(
    [],
    today ? { hour: "2-digit", minute: "2-digit" } : { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" },
  );
  return `${run.label} · ${when}`;
}

export function formatWhen(iso: string | null): string {
  if (!iso) return "precomputed";
  const date = new Date(iso);
  return date.toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function formatDuration(ms: number | null): string {
  if (ms === null) return "–";
  const s = Math.round(ms / 1000);
  return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`;
}
