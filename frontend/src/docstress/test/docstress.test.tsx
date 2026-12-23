import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { App } from "../App";
import { checkTargetUrl, readReport, type Backend, type Info, type RunProgress } from "../backend";
import { FactMatrix } from "../charts/FactMatrix";
import { highlight } from "../highlight";
import { STAGE_NAME, familyName, targetLabel } from "../labels";
import {
  failuresOf,
  familyStageMatrix,
  resultsCsv,
  severity,
  stageSuccess,
  targetMetrics,
  wilson,
} from "../metrics";
import { filteredFailures } from "../pages/FailuresPage";
import { href, navigate, parseHash } from "../state/router";
import type { RunEntry } from "../state/workspace";
import { wordDiff } from "../sourceText";
import { caseFromReport, isReport, type Report, type ResultRow } from "../types";
import expectedCase from "./fixture-case.json";
import fixture from "./fixture-report.json";

// Written by the Python pipeline (naive and reference on the clearance fact).
const report = fixture as unknown as Report;

// jsdom has no scrolling.
window.scrollTo = () => undefined;

const entry: RunEntry = {
  id: "fixture",
  label: "Fixture run",
  source: "file",
  createdAt: null,
  durationMs: null,
  request: null,
  report,
  saved: false,
};

function renderApp(backend: Backend | null = null) {
  return render(<App backend={backend} initialRuns={[entry]} />);
}

async function go(path: string[], params?: Record<string, string>) {
  await act(async () => navigate(path, params));
}

describe("report helpers", () => {
  it("recognises the report format", () => {
    expect(isReport(report)).toBe(true);
    expect(isReport({ format: "something else", results: [] })).toBe(false);
  });

  it("assembles exactly the case file Python writes", () => {
    const key = (expectedCase as { id: string }).id;
    expect(caseFromReport(report, key)).toEqual(expectedCase);
  });

  it("refuses files that are not reports", async () => {
    const file = new File(['{"format":"x"}'], "r.json", { type: "application/json" });
    await expect(readReport(file)).rejects.toThrow(/not a DocStress report/);
  });

  it("marks phrases across line breaks", () => {
    const { container } = render(<p>{highlight("never above 40\n°C here", [{ text: "40 °C", className: "x" }])}</p>);
    expect(container.querySelector("mark.x")?.textContent).toBe("40\n°C");
  });

  it("diffs words", () => {
    const parts = wordDiff("Keep 40 mm clear.", "Keep 45 mm clear.");
    expect(parts.filter((p) => p.kind === "removed").map((p) => p.text.trim())).toEqual(["40"]);
    expect(parts.filter((p) => p.kind === "added").map((p) => p.text.trim())).toEqual(["45"]);
  });
});

describe("metrics", () => {
  it("computes Wilson intervals like stats.py", () => {
    expect(wilson(0, 0).rate).toBeNull();
    const r = wilson(5, 10);
    expect(r.rate).toBe(0.5);
    expect(r.ci95![0]).toBeCloseTo(0.2366, 3);
    expect(r.ci95![1]).toBeCloseTo(0.7634, 3);
  });

  it("counts tests, failures and flips per target", () => {
    const rows = report.results.filter((r) => r.target === "naive");
    const m = targetMetrics(report, "naive");
    expect(m.tests).toBe(rows.length);
    expect(m.failures).toBe(rows.filter((r) => !r.passed).length);
    expect(m.regressions).toBe(rows.filter((r) => r.family !== "original" && r.baseline_passed && !r.passed).length);
    expect(m.robustness.k + m.regressions).toBe(m.robustness.n);
    expect(Object.values(m.failedAt).reduce((a, b) => a + b, 0)).toBe(rows.filter((r) => !r.passed && r.diagnosis.failed_stage).length);
  });

  it("splits stage outcomes without losing tests", () => {
    const rows = report.results.filter((r) => r.target === "naive");
    for (const s of stageSuccess(rows)) expect(s.passed + s.failed + s.hidden + s.notReached).toBe(rows.length);
  });

  it("puts every edited failure in one heatmap cell", () => {
    const cells = familyStageMatrix(report, ["naive"]);
    const total = cells.reduce((a, c) => a + c.failures, 0);
    const expected = report.results.filter((r) => r.target === "naive" && r.family !== "original" && !r.passed && r.diagnosis.failed_stage).length;
    expect(total).toBe(expected);
  });

  it("ranks severity by how misleading a failure is", () => {
    const row = (verdict: string, warned = false, passed = false) =>
      ({ passed, diagnosis: { verdict, warned } }) as unknown as ResultRow;
    expect(severity(row("correct", false, true))).toBeNull();
    expect(severity(row("stale"))).toBe("critical");
    expect(severity(row("missing"))).toBe("high");
    expect(severity(row("ambiguous"))).toBe("high");
    expect(severity(row("ambiguous", true))).toBe("medium");
    expect(severity(row("abstained"))).toBe("medium");
    expect(severity(row("correct"))).toBe("low");
  });

  it("numbers failures in report order", () => {
    const failures = failuresOf(report);
    expect(failures).toHaveLength(report.results.filter((r) => !r.passed).length);
    expect(failures[0]!.id).toBe("F-001");
    expect(failures.at(-1)!.id).toBe(`F-${String(failures.length).padStart(3, "0")}`);
  });

  it("filters failures by URL parameters", () => {
    const failures = failuresOf(report);
    const stage = failures[0]!.row.diagnosis.failed_stage!;
    const filtered = filteredFailures(failures, new URLSearchParams({ stage }));
    expect(filtered.length).toBe(failures.filter((f) => f.row.diagnosis.failed_stage === stage).length);
    expect(filteredFailures(failures, new URLSearchParams({ target: "reference" }))).toHaveLength(
      failures.filter((f) => f.row.target === "reference").length,
    );
  });

  it("writes one CSV line per test", () => {
    const lines = resultsCsv(report).trim().split("\n");
    expect(lines[0]).toMatch(/^key,target,variant/);
    expect(lines).toHaveLength(report.results.length + 1);
  });
});

describe("router and inputs", () => {
  it("parses and builds hashes", () => {
    const route = parseHash("#/failures/fixture/F-002?stage=citation");
    expect(route.path).toEqual(["failures", "fixture", "F-002"]);
    expect(route.params.get("stage")).toBe("citation");
    expect(parseHash("").path).toEqual(["overview"]);
    expect(href(["failures"], { stage: "answer", target: undefined })).toBe("#/failures?stage=answer");
  });

  it("refuses HTTP target URLs with credentials or other schemes", () => {
    expect(checkTargetUrl("http://127.0.0.1:8765/")).toEqual({ url: "http://127.0.0.1:8765" });
    expect(checkTargetUrl("http://user:secret@host")).toHaveProperty("error", expect.stringMatching(/credentials/));
    expect(checkTargetUrl("ftp://host")).toHaveProperty("error");
    expect(checkTargetUrl("not a url")).toHaveProperty("error");
  });
});

describe("fact matrix", () => {
  it("shows only the facts a run tested and opens failures", async () => {
    const user = userEvent.setup();
    let opened = "";
    const limited = { ...report, results: report.results.filter((r) => r.fact === "clearance") };
    render(<FactMatrix report={limited} target="naive" onOpen={(key) => (opened = key)} />);
    const rows = within(screen.getByRole("table")).getAllByRole("row");
    expect(rows).toHaveLength(2); // header + clearance
    const failing = screen.getAllByRole("button").filter((b) => b.textContent && b.textContent !== "");
    await user.click(failing[0]!);
    expect(opened).toMatch(/^naive::/);
  });
});

describe("application", () => {
  it("shows the overview with measured metrics", async () => {
    renderApp();
    expect(await screen.findByRole("heading", { level: 1, name: "Overview" })).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Main" });
    for (const label of ["Overview", "Test Suites", "AI Systems", "Test Runs", "Failure Explorer", "Analytics", "Reports", "Settings"]) {
      expect(within(nav).getByRole("link", { name: label })).toBeInTheDocument();
    }
  });

  it("navigates to every section", async () => {
    renderApp();
    const pages: [string, string][] = [
      ["suites", "Test Suites"],
      ["systems", "AI Systems"],
      ["runs", "Test Runs"],
      ["failures", "Failure Explorer"],
      ["analytics", "Analytics"],
      ["reports", "Reports"],
      ["settings", "Settings"],
    ];
    for (const [id, title] of pages) {
      await go([id]);
      expect(await screen.findByRole("heading", { level: 1, name: title })).toBeInTheDocument();
    }
  });

  it("filters failures and opens one stage by stage", async () => {
    const user = userEvent.setup();
    renderApp();
    await go(["failures"]);
    const all = failuresOf(report);
    expect(await screen.findByRole("heading", { name: `${all.length} failures` })).toBeInTheDocument();

    const stage = all[0]!.row.diagnosis.failed_stage!;
    await user.selectOptions(screen.getByLabelText("Stage"), stage);
    const expected = all.filter((f) => f.row.diagnosis.failed_stage === stage).length;
    expect(await screen.findByRole("heading", { name: `${expected} failure${expected === 1 ? "" : "s"}` })).toBeInTheDocument();
    expect(window.location.hash).toContain(`stage=${stage}`);

    await user.click(screen.getAllByRole("link", { name: /^F-\d{3}$/ })[0]!);
    expect(await screen.findByRole("heading", { name: "Where it failed" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Download case/ })).toBeInTheDocument();
    // No runner in this view, so no replay or shrink buttons that could not work.
    expect(screen.queryByRole("button", { name: /Replay/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /Shrink/ })).toBeNull();
  });

  it("opens the failures of a heatmap cell", async () => {
    const user = userEvent.setup();
    renderApp();
    await go(["analytics"]);
    const cell = familyStageMatrix(report, ["naive"]).find((c) => c.failures > 0)!;
    const name = new RegExp(`^${familyName(cell.family)}, ${STAGE_NAME[cell.stage]}: ${cell.failures} of`);
    const buttons = await screen.findAllByRole("button", { name });
    await user.click(buttons[0]!);
    expect(window.location.hash).toContain(`family=${cell.family}`);
    expect(window.location.hash).toContain(`stage=${cell.stage}`);
    expect(await screen.findByRole("heading", { level: 1, name: "Failure Explorer" })).toBeInTheDocument();
  });

  it("writes an executive summary from the data", async () => {
    renderApp();
    await go(["reports"]);
    const m = targetMetrics(report, "naive");
    expect(await screen.findByText(new RegExp(`${targetLabel("naive")} passed ${m.pass.k} of ${m.pass.n} tests`))).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /CSV/ })).toBeInTheDocument();
  });

  it("switches the theme", async () => {
    const user = userEvent.setup();
    renderApp();
    await user.click(await screen.findByRole("button", { name: "Switch to light theme" }));
    expect(document.documentElement.dataset.theme).toBe("light");
    await user.click(screen.getByRole("button", { name: "Switch to dark theme" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
  });

  it("runs tests with live progress and saves the report", async () => {
    const user = userEvent.setup();
    const catalog: Info = {
      version: "test",
      families: ["boundary_shift", "superseded_edition"],
      targets: [
        { name: "naive", label: "Naive baseline", description: "baseline", kind: "baseline", stages: ["extraction", "retrieval", "answer", "citation"], runs_in: ["cli", "local", "browser"], detail: "" },
        { name: "reference", label: "Reference control", description: "control", kind: "control", stages: ["answer"], runs_in: ["cli", "local", "browser"], detail: "" },
      ],
      suites: [
        {
          id: "arden_hx200",
          title: "Arden HX-200",
          description: "Synthetic",
          dataset: "synthetic",
          documents: ["manual.pdf"],
          facts: [{ id: "clearance", label: "Minimum wall clearance", value: "40 mm", document: "manual" }],
          questions: 1,
          variants: { boundary_shift: 5, superseded_edition: 1 },
          variants_by_fact: { clearance: { boundary_shift: 5, superseded_edition: 1 } },
          source: { id: "arden_hx200", title: "Arden HX-200", description: "", facts: [], documents: [], questions: [{ id: "q", fact: "clearance", text: "How much?" }] },
        },
      ],
    };
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => (release = resolve));
    const seen: RunProgress[] = [];
    const backend: Backend = {
      kind: "local",
      label: "Test runner",
      info: async () => catalog,
      run: async (_request, progress) => {
        const step = { done: 3, total: 7, last: "boundary_shift/clearance/filler_150", tally: { naive: { tests: 6, failed: 2 } } };
        seen.push(step);
        progress(step);
        await gate;
        return report;
      },
      cancel: async () => undefined,
      replay: async () => ({ reproduced: true, documents_identical: true, differences: [] }),
      shrink: async () => ({ case: {}, blocks: [3, 1], documents: [2, 1] }),
      checkHttp: async () => ({ reachable: true, status: 200, extracted: false, detail: "Reachable" }),
    };
    render(<App backend={backend} initialRuns={[entry]} />);
    await go(["runs"]);
    const start = await screen.findByRole("button", { name: "Run tests" });
    await user.click(start);
    expect(await screen.findByRole("progressbar", { name: "Run progress" })).toHaveAttribute("aria-valuenow", "3");
    expect(screen.getByText(/of 7 variants/)).toBeInTheDocument();
    await act(async () => release());
    expect(await screen.findByText("Run finished", { selector: "strong" })).toBeInTheDocument();
    expect(seen).toHaveLength(1);
  });
});
