/** Regression tests for the defects fixed in the pre-release quality review. */
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { App } from "../App";
import Landscape3D from "../charts/Landscape3D";
import { familyStageMatrix } from "../metrics";
import { navigate } from "../state/router";
import { reportFingerprint, sameReport } from "../state/reportIdentity";
import type { RunEntry } from "../state/workspace";
import type { Report } from "../types";
import fixture from "./fixture-report.json";

const report = fixture as unknown as Report;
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

async function go(path: string[]) {
  await act(async () => navigate(path));
}

function runOptions(): string[] {
  const select = screen.getByRole("combobox", { name: "Run shown" }) as HTMLSelectElement;
  return [...select.options].map((o) => o.textContent ?? "");
}

async function openFile(name: string, content: unknown) {
  const input = document.querySelector('input[type="file"]') as HTMLInputElement;
  const file = new File([JSON.stringify(content)], name, { type: "application/json" });
  await act(async () => {
    fireEvent.change(input, { target: { files: [file] } });
  });
}

describe("report identity", () => {
  it("is the content, not the object or the file name", () => {
    const copy = JSON.parse(JSON.stringify(report)) as Report;
    expect(sameReport(report, copy)).toBe(true);
    expect(reportFingerprint(copy)).toBe(reportFingerprint(report));
    const changed = { ...copy, results: copy.results.slice(1) } as Report;
    expect(sameReport(report, changed)).toBe(false);
  });
});

describe("opening the same report twice", () => {
  it("shows the run already open instead of adding a second entry", async () => {
    render(<App backend={null} initialRuns={[entry]} />);
    await go(["reports"]);
    expect(runOptions()).toEqual(["Fixture run"]);

    // Same content as the run already shown, under another name.
    await openFile("copy-of-fixture.json", report);
    expect(await screen.findByText("Already open")).toBeInTheDocument();
    expect(runOptions()).toEqual(["Fixture run"]);

    // A different report is added once ...
    const other = { ...report, results: report.results.slice(1) };
    await openFile("other.json", other);
    expect(await screen.findByText("Report opened")).toBeInTheDocument();
    expect(runOptions()).toHaveLength(2);
    expect(runOptions()[0]).toMatch(/^other\.json/);

    // ... and opening it again, renamed, selects it instead of adding a third entry.
    await act(async () => navigate(["reports"]));
    (screen.getByRole("combobox", { name: "Run shown" }) as HTMLSelectElement).value = "fixture";
    await openFile("other-again.json", other);
    expect(runOptions()).toHaveLength(2);
    expect((screen.getByRole("combobox", { name: "Run shown" }) as HTMLSelectElement).selectedOptions[0]?.textContent).toMatch(
      /^other\.json/,
    );
  });

  it("explains a file that is not a report", async () => {
    render(<App backend={null} initialRuns={[entry]} />);
    await go(["reports"]);
    await openFile("notes.json", { hello: "world" });
    expect(await screen.findByText("Could not open the report")).toBeInTheDocument();
    expect(screen.getByText(/not a DocStress report/)).toBeInTheDocument();
    expect(runOptions()).toEqual(["Fixture run"]);
  });
});

describe("run selection on narrow screens", () => {
  it("offers labelled suite and run selects above the page that drive the same state", async () => {
    const user = userEvent.setup();
    const second: RunEntry = { ...entry, id: "second", label: "Second run", report: { ...report, results: report.results.slice(2) } };
    const { container } = render(<App backend={null} initialRuns={[entry, second]} />);
    const bar = container.querySelector(".ds-context-bar") as HTMLElement;
    expect(bar).not.toBeNull();
    const runSelect = within(bar).getByRole("combobox", { name: "Run" });
    await user.selectOptions(runSelect, "second");
    expect((screen.getByRole("combobox", { name: "Run shown" }) as HTMLSelectElement).value).toBe("second");
  });
});

describe("3D landscape layout", () => {
  function numbers(points: string): number[][] {
    return points
      .trim()
      .split(/\s+/)
      .map((p) => p.split(",").map(Number));
  }

  it("keeps labels inside the drawing and the height axis left of every bar", async () => {
    const cells = familyStageMatrix(report, ["naive", "reference"]);
    const { container } = render(<Landscape3D cells={cells} measure="count" caption="Failures by family and stage" />);
    const svg = container.querySelector("svg.ds-landscape-svg") as SVGSVGElement;
    const width = Number(svg.getAttribute("width"));
    const height = Number(svg.getAttribute("height"));

    // Every label's estimated box (11px text) lies inside the drawing.
    for (const text of svg.querySelectorAll("text")) {
      const x = Number(text.getAttribute("x"));
      const y = Number(text.getAttribute("y"));
      const w = (text.textContent ?? "").length * 6.4;
      const anchor = text.getAttribute("text-anchor");
      const left = anchor === "middle" ? x - w / 2 : anchor === "end" ? x - w : x;
      expect(left).toBeGreaterThanOrEqual(-1);
      expect(left + w).toBeLessThanOrEqual(width + 1);
      expect(y - 10).toBeGreaterThanOrEqual(-1);
      expect(y + 3).toBeLessThanOrEqual(height + 1);
    }

    // The "0" tick sits left of every bar, and the tick labels are drawn after the bars.
    const ticks = [...svg.querySelectorAll("text.ds-tick:not(.ds-tick-strong)")];
    const zero = ticks.find((t) => t.textContent === "0")!;
    const barXs = [...svg.querySelectorAll(".ds-bar3d polygon")].flatMap((p) => numbers(p.getAttribute("points")!).map(([x]) => x!));
    expect(Number(zero.getAttribute("x"))).toBeLessThan(Math.min(...barXs));
    const lastBar = [...svg.querySelectorAll(".ds-bar3d")].at(-1)!;
    expect(lastBar.compareDocumentPosition(zero) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});

describe("the selected run and the address agree", () => {
  const second: RunEntry = { ...entry, id: "second", label: "Second run", report: { ...report, results: report.results.slice(2) } };
  const selected = () => (screen.getByRole("combobox", { name: "Run shown" }) as HTMLSelectElement).value;

  it("adopts a run named in a link and moves the page when another run is selected", async () => {
    const user = userEvent.setup();
    render(<App backend={null} initialRuns={[entry, second]} />);
    expect(selected()).toBe("fixture");

    // A link to the failures of the second run selects that run.
    await act(async () => navigate(["failures"], { run: "second", target: "naive" }));
    expect(selected()).toBe("second");

    // Choosing another run in the selector rewrites the address and keeps the filters.
    await user.selectOptions(screen.getByRole("combobox", { name: "Run shown" }), "fixture");
    expect(window.location.hash).toContain("run=fixture");
    expect(window.location.hash).toContain("target=naive");

    // On a failure of one run, selecting another run returns to that run's failure list.
    const id = "F-001";
    await act(async () => navigate(["failures", "fixture", id]));
    await user.selectOptions(screen.getByRole("combobox", { name: "Run shown" }), "second");
    expect(window.location.hash.startsWith("#/failures?")).toBe(true);
    expect(window.location.hash).toContain("run=second");
  });
});

describe("opening a case file as a report", () => {
  it("says what the file is and how to use it", async () => {
    render(<App backend={null} initialRuns={[entry]} />);
    await go(["reports"]);
    await openFile("case.json", { format: "docstress-case/1", id: "x" });
    expect(await screen.findByText(/This is a DocStress case file, not a report/)).toBeInTheDocument();
  });
});

describe("run names in selectors", () => {
  it("adds the date unless the run is from today", async () => {
    const { runOptionLabel } = await import("../pages/shared");
    const now = new Date("2026-12-23T18:00:00");
    const run = { ...entry, label: "3 targets", createdAt: "2026-12-23T09:55:00" };
    expect(runOptionLabel(run, now)).toMatch(/^3 targets · \d/);
    expect(runOptionLabel(run, now)).not.toMatch(/Dec/);
    expect(runOptionLabel({ ...run, createdAt: "2026-12-20T09:55:00" }, now)).toMatch(/Dec/);
    expect(runOptionLabel({ ...run, source: "sample" }, now)).toBe("Sample run");
  });
});

describe("stages a target does not expose", () => {
  // The reference control with its extraction stage hidden on every test, as a blind target reports it.
  const hidden = JSON.parse(JSON.stringify(report)) as Report;
  for (const row of hidden.results)
    if (row.target === "reference")
      for (const stage of row.diagnosis.stages) if (stage.stage === "extraction") stage.status = "unobservable";

  it("are marked, not counted as zero failures", async () => {
    const { targetMetrics } = await import("../metrics");
    expect(targetMetrics(hidden, "reference").exposed.extraction).toBe(false);
    expect(targetMetrics(hidden, "reference").exposed.answer).toBe(true);
    expect(targetMetrics(hidden, "naive").exposed.extraction).toBe(true);

    render(<App backend={null} initialRuns={[{ ...entry, report: hidden }]} />);
    await go(["reports"]);
    const table = (await screen.findByText("Comparative metrics")).closest("section")!;
    const row = within(table).getByRole("rowheader", { name: /Reference/ }).closest("tr")!;
    expect(within(row).getByText(/not exposed/)).toBeInTheDocument();
  });
});

describe("3D height axis", () => {
  it("never repeats a tick value", () => {
    const cells = familyStageMatrix(report, ["naive"]).map((c, i) => ({ ...c, failures: i === 0 ? 1 : 0 }));
    const { container } = render(<Landscape3D cells={cells} measure="count" caption="One failure" />);
    const ticks = [...container.querySelectorAll("text.ds-tick:not(.ds-tick-strong)")].map((t) => t.textContent);
    expect(ticks).toEqual(["0", "1"]);
  });
});
