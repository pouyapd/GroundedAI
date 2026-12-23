import { Cpu, Database, Monitor, Moon, Shield, Sun, Trash2 } from "lucide-react";
import { useState } from "react";

import { count } from "../format";
import type { MotionChoice, ThemeChoice } from "../state/preferences";
import { MAX_SAVED_RUNS } from "../state/storage";
import { useWorkspace } from "../state/workspace";
import { Badge, Button, Card, Dialog, Segmented } from "../ui/ui";
import { PageHeader } from "./shared";

interface Props {
  theme: ThemeChoice;
  onTheme: (value: ThemeChoice) => void;
  motion: MotionChoice;
  onMotion: (value: MotionChoice) => void;
}

const MODE_TEXT = {
  local: "Local server (docstress ui). Runs, replay and shrink use Python on this computer.",
  browser: "Python in this browser (Pyodide in a Web Worker). Nothing is uploaded; documents are generated on this device.",
  viewer: "Viewer only: no runner is available. You can open and explore saved reports.",
};

export function SettingsPage({ theme, onTheme, motion, onMotion }: Props) {
  const ws = useWorkspace();
  const saved = ws.runs.filter((r) => r.saved).length;
  const [confirm, setConfirm] = useState(false);

  return (
    <>
      <PageHeader title="Settings" lead="Preferences are kept in this browser only. DocStress has no accounts." />
      <div className="ds-grid ds-grid-2">
        <Card title="Appearance">
          <div className="ds-setting">
            <div>
              <p className="ds-setting-title">Theme</p>
              <p className="ds-muted ds-small">Dark is the default.</p>
            </div>
            <Segmented
              label="Theme"
              value={theme}
              onChange={onTheme}
              options={[
                { value: "dark", label: <><Moon size={14} aria-hidden="true" /> Dark</> },
                { value: "light", label: <><Sun size={14} aria-hidden="true" /> Light</> },
                { value: "system", label: <><Monitor size={14} aria-hidden="true" /> System</> },
              ]}
            />
          </div>
          <div className="ds-setting">
            <div>
              <p className="ds-setting-title">Motion</p>
              <p className="ds-muted ds-small">“System” follows your operating system’s reduced-motion setting.</p>
            </div>
            <Segmented
              label="Motion"
              value={motion}
              onChange={onMotion}
              options={[
                { value: "system", label: "System" },
                { value: "reduce", label: "Reduce" },
              ]}
            />
          </div>
        </Card>

        <Card title="Runtime">
          <div className="ds-setting">
            <div>
              <p className="ds-setting-title">
                <Cpu size={14} aria-hidden="true" /> Where tests run
              </p>
              <p className="ds-muted ds-small">{MODE_TEXT[ws.mode]}</p>
            </div>
            <Badge tone={ws.mode === "viewer" ? "warn" : "good"}>{ws.backend?.label ?? "Viewer"}</Badge>
          </div>
          {ws.mode === "browser" && (
            <div className="ds-setting">
              <div>
                <p className="ds-setting-title">Python runtime</p>
                <p className="ds-muted ds-small" aria-live="polite">
                  {ws.runtimeReady ? "Started and ready." : (ws.runtimeStage ?? "Starts on the first run: Pyodide and its packages are downloaded from the jsDelivr CDN, then cached by the browser.")}
                </p>
              </div>
              <Button
                onClick={() => void ws.startRuntime()}
                disabled={ws.runtimeReady || Boolean(ws.runtimeStage && !ws.runtimeReady)}
                loading={Boolean(ws.runtimeStage) && !ws.runtimeReady}
              >
                {ws.runtimeReady ? "Ready" : "Start now"}
              </Button>
            </div>
          )}
          <div className="ds-setting">
            <div>
              <p className="ds-setting-title">Version</p>
              <p className="ds-muted ds-small">DocStress {ws.catalog?.version ?? ws.activeRun?.report.docstress ?? "unknown"}</p>
            </div>
          </div>
        </Card>

        <Card title="Saved runs">
          <div className="ds-setting">
            <div>
              <p className="ds-setting-title">
                <Database size={14} aria-hidden="true" /> {count(saved, "run")} saved in this browser
              </p>
              <p className="ds-muted ds-small">
                {ws.storageAvailable
                  ? `The newest ${MAX_SAVED_RUNS} runs are kept (IndexedDB). The sample run is part of the page and is not stored.`
                  : "This browser does not allow storage here, so runs last until the page is closed."}
              </p>
            </div>
            <Button variant="danger" icon={Trash2} disabled={!saved} onClick={() => setConfirm(true)}>
              Delete all
            </Button>
          </div>
        </Card>

        <Card title="Data handling">
          <ul className="ds-summary-list">
            <li>
              <Shield size={14} aria-hidden="true" /> Test documents are generated from the synthetic suite on this device; no
              document is uploaded.
            </li>
            <li>No API keys are asked for or stored. HTTP target URLs are kept for this tab only and may not contain credentials.</li>
            <li>
              No analytics or tracking. Fonts and icons are bundled with the page; in the browser demo the Python runtime is
              the only download from a third party (jsDelivr), and nothing is sent back.
            </li>
          </ul>
        </Card>
      </div>

      <Dialog open={confirm} title="Delete all saved runs?" onClose={() => setConfirm(false)}>
        <p>
          This removes {count(saved, "run")} from this browser. Download any report you want to keep first. The sample run stays.
        </p>
        <div className="ds-dialog-actions">
          <Button onClick={() => setConfirm(false)}>Cancel</Button>
          <Button
            variant="danger"
            icon={Trash2}
            onClick={() => {
              void ws.clearSavedRuns().then(() => ws.notify({ tone: "info", title: "Saved runs deleted" }));
              setConfirm(false);
            }}
          >
            Delete
          </Button>
        </div>
      </Dialog>
    </>
  );
}
