import { useEffect, useRef } from "react";

import type { Backend } from "./backend";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { FailureDetailPage } from "./pages/FailureDetailPage";
import { FailuresPage } from "./pages/FailuresPage";
import { OverviewPage } from "./pages/OverviewPage";
import { ReportsPage } from "./pages/ReportsPage";
import { RunsPage } from "./pages/RunsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SuitesPage } from "./pages/SuitesPage";
import { SystemsPage } from "./pages/SystemsPage";
import { NAV, Shell } from "./shell/Shell";
import { usePreferences } from "./state/preferences";
import { href, parseHash, useHash } from "./state/router";
import { WorkspaceProvider, useWorkspace, type RunEntry } from "./state/workspace";

interface Props {
  backend: Backend | null;
  samplesUrl?: string;
  catalogUrl?: string;
  initialRuns?: RunEntry[];
}

export function App({ backend, samplesUrl, catalogUrl, initialRuns }: Props) {
  return (
    <WorkspaceProvider backend={backend} samplesUrl={samplesUrl} catalogUrl={catalogUrl} initialRuns={initialRuns}>
      <Routes />
    </WorkspaceProvider>
  );
}

const SECTIONS = new Set(NAV.map((n) => n.id));

function Routes() {
  const prefs = usePreferences();
  const ws = useWorkspace();
  const { path, params } = parseHash(useHash());
  const section = SECTIONS.has(path[0]!) ? path[0]! : "overview";
  const navItem = NAV.find((n) => n.id === section)!;

  // A run named in the address (failure list ?run=, failure detail path) becomes the selected run, once per address.
  const urlRun = section === "failures" ? (path[1] && path[2] ? path[1] : params.get("run")) : null;
  const adopted = useRef<string | null>(null);
  const { getRun, activeRun, setActiveRun, suiteId } = ws;
  useEffect(() => {
    if (!urlRun) {
      adopted.current = null;
      return;
    }
    if (urlRun === adopted.current) return;
    if (!getRun(urlRun)) {
      // A sample of another suite is fetched once its suite is selected; adopt it when it arrives.
      if (urlRun.startsWith("sample-") && suiteId !== urlRun.slice("sample-".length)) setActiveRun(urlRun);
      return;
    }
    adopted.current = urlRun;
    if (activeRun?.id !== urlRun) setActiveRun(urlRun);
  }, [urlRun, getRun, activeRun, setActiveRun, suiteId]);
  const crumbs: { label: string; to?: string }[] = [{ label: navItem.label, to: href([section]) }];

  let page;
  switch (section) {
    case "suites": {
      const suiteId = path[1];
      if (suiteId) crumbs.push({ label: ws.catalog?.suites.find((s) => s.id === suiteId)?.title ?? suiteId });
      page = <SuitesPage suiteId={suiteId} />;
      break;
    }
    case "systems":
      page = <SystemsPage />;
      break;
    case "runs":
      page = <RunsPage key={ws.suiteId} />;
      break;
    case "failures":
      if (path[1] && path[2]) {
        crumbs.push({ label: path[2] });
        page = <FailureDetailPage runId={path[1]} failureId={path[2]} params={params} />;
      } else {
        page = <FailuresPage params={params} />;
      }
      break;
    case "analytics":
      page = <AnalyticsPage />;
      break;
    case "reports":
      page = <ReportsPage />;
      break;
    case "settings":
      page = <SettingsPage theme={prefs.theme} onTheme={prefs.setTheme} motion={prefs.motion} onMotion={prefs.setMotion} />;
      break;
    default:
      page = <OverviewPage />;
  }

  // A new page: title, scroll to the top, and move focus to the content for screen readers.
  const pageKey = path.join("/");
  const first = useRef(true);
  useEffect(() => {
    const last = crumbs.at(-1)?.label;
    document.title = last && last !== "Overview" ? `${last} · DocStress` : "DocStress";
    if (first.current) {
      first.current = false;
      return;
    }
    window.scrollTo({ top: 0 });
    document.getElementById("ds-main")?.focus({ preventScroll: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pageKey]);

  return (
    <Shell section={section} crumbs={crumbs} theme={prefs.theme} resolvedTheme={prefs.resolved} onTheme={prefs.setTheme}>
      <div className="ds-page" key={section}>
        {page}
      </div>
    </Shell>
  );
}
