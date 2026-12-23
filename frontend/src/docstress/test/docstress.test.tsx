import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { App } from "../App";
import { readReport } from "../backend";
import { highlight } from "../components/FailureView";
import { Heatmap } from "../components/Heatmap";
import { settingsLine } from "../components/Overview";
import { caseFromReport, isReport, settingColumns, type Report } from "../types";
import expectedCase from "./fixture-case.json";
import fixture from "./fixture-report.json";

// Written by the Python pipeline (naive and reference on the clearance fact).
const report = fixture as unknown as Report;

describe("report helpers", () => {
  it("recognises the report format", () => {
    expect(isReport(report)).toBe(true);
    expect(isReport({ format: "something else", results: [] })).toBe(false);
  });

  it("assembles exactly the case file Python writes", () => {
    const key = (expectedCase as { id: string }).id;
    expect(caseFromReport(report, key)).toEqual(expectedCase);
  });

  it("orders heatmap columns by edit", () => {
    const columns = settingColumns(report).map((c) => c.setting);
    expect(columns[0]).toBe("original");
    expect(columns.indexOf("page_split_before_value")).toBeLessThan(columns.indexOf("filler_150"));
    expect(columns).toContain("superseded_edition");
  });

  it("flattens target settings into one line", () => {
    expect(settingsLine({ name: "naive", chunk_size: 500, top_k: 3 })).toBe("chunk size 500 · top k 3");
    expect(settingsLine({ name: "grounded", settings: { quality: "light" } })).toBe("quality light");
  });

  it("marks phrases across line breaks", () => {
    const { container } = render(<p>{highlight("never above 40\n°C here", [{ text: "40 °C", className: "x" }])}</p>);
    expect(container.querySelector("mark.x")?.textContent).toBe("40\n°C");
  });

  it("refuses files that are not reports", async () => {
    const file = new File(['{"format":"x"}'], "r.json", { type: "application/json" });
    await expect(readReport(file)).rejects.toThrow(/not a DocStress report/);
  });
});

describe("explorer", () => {
  it("shows a cell per fact and edit and opens the failure", async () => {
    const user = userEvent.setup();
    let picked = "";
    render(<Heatmap report={report} target="naive" selected={null} onSelect={(key) => (picked = key)} />);
    const failing = screen.getAllByRole("button", { name: /failed at/ });
    expect(failing.length).toBe(report.results.filter((r) => r.target === "naive" && !r.passed).length);
    await user.click(failing[0]!);
    expect(picked).toMatch(/^naive::/);
  });

  it("shows only the facts a run tested", () => {
    const limited = { ...report, results: report.results.filter((r) => r.fact === "clearance") };
    render(<Heatmap report={limited} target="naive" selected={null} onSelect={() => undefined} />);
    const rows = within(screen.getByRole("table")).getAllByRole("row");
    expect(rows).toHaveLength(2); // the header and clearance
    expect(rows[1]).toHaveTextContent("Minimum wall clearance");
  });

  it("opens a report, shows targets and explains a failure stage by stage", async () => {
    const user = userEvent.setup();
    render(<App backend={null} />);
    const file = new File([JSON.stringify(report)], "report.json", { type: "application/json" });
    await user.upload(screen.getByLabelText("Open a report"), file);
    expect(await screen.findByRole("article", { name: "Target naive" })).toBeInTheDocument();
    expect(screen.getByRole("article", { name: "Target reference" })).toHaveTextContent("No failures.");

    const cell = screen.getAllByRole("button", { name: /Break before value: failed at citation/ })[0]!;
    await user.click(cell);
    const view = screen.getByRole("region", { name: /How much free space/ });
    const stages = within(view).getByRole("list", { name: "Stages" });
    expect(stages).toHaveTextContent("Citation");
    expect(within(view).getByRole("button", { name: "Download reproducible case" })).toBeInTheDocument();
    // Without a runner there is nothing to replay from the page.
    expect(within(view).queryByRole("button", { name: "Replay now" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Table" }));
    expect(screen.getAllByRole("row").length).toBeGreaterThan(1);
  });
});
