import {
  BarChart3,
  BookOpen,
  Bug,
  CheckCircle2,
  ChevronsLeft,
  ChevronsRight,
  CircleAlert,
  Cpu,
  FileText,
  FlaskConical,
  HelpCircle,
  Info,
  LayoutDashboard,
  Layers,
  Loader2,
  Menu,
  Monitor,
  Moon,
  Play,
  Settings,
  Sun,
  X,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";

import { runOptionLabel } from "../pages/shared";
import { href, navigate } from "../state/router";
import type { ThemeChoice } from "../state/preferences";
import { useWorkspace } from "../state/workspace";
import { Dialog, IconButton, Logo } from "../ui/ui";

export interface NavItem {
  id: string;
  label: string;
  icon: LucideIcon;
}

export const NAV: NavItem[] = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "suites", label: "Test Suites", icon: Layers },
  { id: "systems", label: "AI Systems", icon: Cpu },
  { id: "runs", label: "Test Runs", icon: Play },
  { id: "failures", label: "Failure Explorer", icon: Bug },
  { id: "analytics", label: "Analytics", icon: BarChart3 },
  { id: "reports", label: "Reports", icon: FileText },
  { id: "settings", label: "Settings", icon: Settings },
];

const DOCS_URL = "https://github.com/pouyapd/GroundedAI/blob/main/docs/docstress/README.md";

function readCollapsed(): boolean {
  try {
    return window.localStorage.getItem("docstress.sidebar") === "collapsed";
  } catch {
    return false;
  }
}

interface ShellProps {
  section: string;
  crumbs: { label: string; to?: string }[];
  theme: ThemeChoice;
  resolvedTheme: "dark" | "light";
  onTheme: (theme: ThemeChoice) => void;
  children: ReactNode;
}

export function Shell({ section, crumbs, theme, resolvedTheme, onTheme, children }: ShellProps) {
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);

  function toggleCollapsed() {
    setCollapsed((value) => {
      try {
        window.localStorage.setItem("docstress.sidebar", value ? "expanded" : "collapsed");
      } catch {
        // ignore
      }
      return !value;
    });
  }

  // Close the mobile menu after navigating.
  useEffect(() => {
    const close = () => setMobileOpen(false);
    window.addEventListener("hashchange", close);
    return () => window.removeEventListener("hashchange", close);
  }, []);

  return (
    <div className={`ds-app${collapsed ? " ds-collapsed" : ""}${mobileOpen ? " ds-mobile-open" : ""}`}>
      {/* The address holds the route (#/...), so the link moves focus without changing it. */}
      <a
        className="ds-skip"
        href="#ds-main"
        onClick={(event) => {
          event.preventDefault();
          document.getElementById("ds-main")?.focus();
        }}
      >
        Skip to content
      </a>
      <Sidebar section={section} collapsed={collapsed} onToggle={toggleCollapsed} onClose={() => setMobileOpen(false)} />
      {mobileOpen && <div className="ds-scrim" onClick={() => setMobileOpen(false)} aria-hidden="true" />}
      <div className="ds-main-col">
        <Topbar
          crumbs={crumbs}
          theme={theme}
          resolvedTheme={resolvedTheme}
          onTheme={onTheme}
          onMenu={() => setMobileOpen(true)}
          onHelp={() => setHelpOpen(true)}
        />
        <main id="ds-main" className="ds-main" tabIndex={-1}>
          <ContextSelects className="ds-context-bar" labelled />
          {children}
        </main>
      </div>
      <HelpDialog open={helpOpen} onClose={() => setHelpOpen(false)} />
      <Toasts />
    </div>
  );
}

function Sidebar({ section, collapsed, onToggle, onClose }: { section: string; collapsed: boolean; onToggle: () => void; onClose: () => void }) {
  const { mode, execution } = useWorkspace();
  return (
    <nav className="ds-sidebar" aria-label="Main">
      <div className="ds-brand">
        <a href={href(["overview"])} className="ds-brand-link" aria-label="DocStress overview">
          <Logo />
          <span className="ds-wordmark">DocStress</span>
        </a>
        <IconButton icon={X} label="Close menu" className="ds-mobile-only" onClick={onClose} />
      </div>
      <ul className="ds-nav">
        {NAV.map((item) => {
          const active = item.id === section;
          const running = item.id === "runs" && (execution.status === "running" || execution.status === "starting");
          return (
            <li key={item.id}>
              <a href={href([item.id])} className="ds-nav-link" aria-current={active ? "page" : undefined} title={collapsed ? item.label : undefined}>
                <item.icon size={17} aria-hidden="true" />
                <span className="ds-nav-label">{item.label}</span>
                {running && <span className="ds-nav-pulse" role="img" aria-label="running" />}
              </a>
            </li>
          );
        })}
      </ul>
      <div className="ds-sidebar-foot">
        <div className="ds-env" title="Where tests run">
          {mode === "browser" ? <FlaskConical size={15} aria-hidden="true" /> : mode === "local" ? <Monitor size={15} aria-hidden="true" /> : <BookOpen size={15} aria-hidden="true" />}
          <span className="ds-nav-label">
            {mode === "browser" ? "Runs in this browser" : mode === "local" ? "Local server" : "Viewer only"}
          </span>
        </div>
        <button type="button" className="ds-collapse-btn" onClick={onToggle} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}>
          {collapsed ? <ChevronsRight size={16} aria-hidden="true" /> : <ChevronsLeft size={16} aria-hidden="true" />}
          <span className="ds-nav-label">Collapse</span>
        </button>
      </div>
    </nav>
  );
}

function RunStatus() {
  const { execution } = useWorkspace();
  const p = execution.progress;
  let content: ReactNode;
  let tone = "idle";
  if (execution.status === "starting") {
    content = (
      <>
        <Loader2 size={14} className="ds-spin" aria-hidden="true" /> Starting runtime
      </>
    );
    tone = "running";
  } else if (execution.status === "running") {
    content = (
      <>
        <Loader2 size={14} className="ds-spin" aria-hidden="true" /> Running {p ? `${p.done}/${p.total}` : ""}
      </>
    );
    tone = "running";
  } else if (execution.status === "finished") {
    content = (
      <>
        <CheckCircle2 size={14} aria-hidden="true" /> Run finished
      </>
    );
    tone = "good";
  } else if (execution.status === "failed") {
    content = (
      <>
        <CircleAlert size={14} aria-hidden="true" /> Run failed
      </>
    );
    tone = "bad";
  } else if (execution.status === "cancelled") {
    content = <>Run stopped</>;
  } else {
    content = <>No run in progress</>;
  }
  return (
    <a href={href(["runs"])} className={`ds-status ds-status-${tone}`} aria-live="polite">
      {content}
    </a>
  );
}

/** The suite and the run whose data every page shows. In the top bar on wide screens, above the page on narrow ones. */
function ContextSelects({ className, labelled = false }: { className?: string; labelled?: boolean }) {
  const { suites, suiteId, setSuiteId, runs, runsLoading, activeRun, setActiveRun } = useWorkspace();
  // Only the runs of the suite on screen: a run always belongs to the suite next to it.
  const suiteRuns = runs.filter((r) => r.report.suite.id === suiteId);
  if (suites.length === 0 && runs.length === 0) return null;
  return (
    <div className={`ds-top-context${className ? ` ${className}` : ""}`}>
      {suites.length > 0 && (
        <label className="ds-top-select">
          <span className={labelled ? "ds-top-select-label" : "ds-sr-only"}>{labelled ? "Suite" : "Suite shown"}</span>
          <Layers size={14} aria-hidden="true" />
          <select value={suiteId} onChange={(event) => setSuiteId(event.target.value)}>
            {suites.map((s) => (
              <option key={s.id} value={s.id}>
                {s.title}
              </option>
            ))}
          </select>
        </label>
      )}
      {(suiteRuns.length > 0 || runsLoading) && (
        <label className="ds-top-select">
          <span className={labelled ? "ds-top-select-label" : "ds-sr-only"}>{labelled ? "Run" : "Run shown"}</span>
          <FileText size={14} aria-hidden="true" />
          <select value={activeRun?.id ?? ""} onChange={(event) => setActiveRun(event.target.value)} disabled={suiteRuns.length === 0}>
            {suiteRuns.length === 0 && <option value="">Loading…</option>}
            {suiteRuns.map((r) => (
              <option key={r.id} value={r.id}>
                {runOptionLabel(r)}
              </option>
            ))}
          </select>
        </label>
      )}
    </div>
  );
}

function Topbar({
  crumbs,
  theme,
  resolvedTheme,
  onTheme,
  onMenu,
  onHelp,
}: {
  crumbs: { label: string; to?: string }[];
  theme: ThemeChoice;
  resolvedTheme: "dark" | "light";
  onTheme: (theme: ThemeChoice) => void;
  onMenu: () => void;
  onHelp: () => void;
}) {
  const { mode } = useWorkspace();
  const workspace = mode === "browser" ? "Browser workspace" : mode === "local" ? "Local workspace" : "Viewer";
  return (
    <header className="ds-topbar">
      <IconButton icon={Menu} label="Open menu" className="ds-mobile-only" onClick={onMenu} />
      <nav aria-label="Breadcrumb" className="ds-crumbs">
        <ol>
          <li className="ds-crumb-workspace">{workspace}</li>
          {crumbs.map((c, i) => (
            <li key={i}>
              {c.to && i < crumbs.length - 1 ? (
                <a href={c.to}>{c.label}</a>
              ) : (
                <span aria-current={i === crumbs.length - 1 ? "page" : undefined}>{c.label}</span>
              )}
            </li>
          ))}
        </ol>
      </nav>
      <div className="ds-topbar-tools">
        <ContextSelects className="ds-hide-sm" />
        <RunStatus />
        <IconButton
          icon={resolvedTheme === "dark" ? Sun : Moon}
          label={resolvedTheme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
          onClick={() => onTheme(resolvedTheme === "dark" ? "light" : "dark")}
          data-theme-choice={theme}
        />
        <IconButton icon={HelpCircle} label="Help and documentation" onClick={onHelp} />
      </div>
    </header>
  );
}

function HelpDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <Dialog open={open} title="How DocStress works" onClose={onClose} wide>
      <p>
        DocStress tests document question answering systems by editing the documents in controlled ways. It writes and renders
        the documents itself, so the correct answer after every edit is known in advance. No language model judges the answers.
      </p>
      <ol className="ds-help-steps">
        <li>
          <strong>Pick a suite and targets.</strong> A suite is a set of documents with known facts; a target is the system under
          test (GroundedAI, the naive baseline, or your own system over HTTP).
        </li>
        <li>
          <strong>Run.</strong> Every edit is applied to freshly rendered PDFs; each target gets a fresh index per edit.
        </li>
        <li>
          <strong>Read where it breaks.</strong> Each failure is traced to the first stage that failed: extraction, retrieval,
          answer or citation. A stage a target does not expose is reported as not exposed, never guessed.
        </li>
        <li>
          <strong>Reproduce.</strong> Download any failure as a case file; replay checks that the PDFs are byte-identical and the
          diagnosis is the same, and shrinking removes everything the failure does not need.
        </li>
      </ol>
      <h3>Terms</h3>
      <dl className="ds-glossary">
        <dt>Flip (regression)</dt>
        <dd>A test that passed on the original documents and fails after the edit.</dd>
        <dt>Robustness</dt>
        <dd>The share of tests that passed on the original documents and still pass after the edit.</dd>
        <dt>Latent failure</dt>
        <dd>A stage failed (for example retrieval) although the final answer was right.</dd>
        <dt>Severity</dt>
        <dd>A triage rule of this interface: an outdated value stated as fact is critical; a wrong citation behind a right answer is low.</dd>
      </dl>
      <p className="ds-muted">
        Keyboard: <kbd>/</kbd> focuses the failure search, <kbd>j</kbd> / <kbd>k</kbd> move between failures, <kbd>Esc</kbd> closes
        dialogs.
      </p>
      <p>
        <a href={DOCS_URL} target="_blank" rel="noreferrer">
          Full documentation: method, HTTP protocol, results and limits ↗
        </a>
      </p>
    </Dialog>
  );
}

function Toasts() {
  const { toasts, dismiss } = useWorkspace();
  return (
    <div className="ds-toasts" role="region" aria-label="Notifications" aria-live="polite">
      {toasts.map((t) => (
        <div key={t.id} className={`ds-toast ds-toast-${t.tone}`} role={t.tone === "error" ? "alert" : "status"}>
          {t.tone === "success" ? (
            <CheckCircle2 size={16} aria-hidden="true" />
          ) : t.tone === "error" ? (
            <CircleAlert size={16} aria-hidden="true" />
          ) : (
            <Info size={16} aria-hidden="true" />
          )}
          <div>
            <strong>{t.title}</strong>
            {t.body && <p>{t.body}</p>}
          </div>
          <IconButton icon={X} label="Dismiss" onClick={() => dismiss(t.id)} />
        </div>
      ))}
    </div>
  );
}

export function go(path: string[], params?: Record<string, string | undefined | null>) {
  navigate(path, params);
}
