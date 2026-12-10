import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { App } from "../App";
import type { WhoAmI } from "../api/types";
import { pageList } from "../lib/format";
import { STATUS, documentPage, fakeApi, readyDocument } from "./fixtures";

const MEMBER: WhoAmI = { tenant: "acme", role: "member", auth_required: true };
const MULTI_TENANT = { ...STATUS, auth_required: true, multi_tenant: true };

async function openTab(name: string) {
  const nav = screen.getByRole("navigation", { name: "Sections" });
  await userEvent.click(within(nav).getByRole("button", { name }));
}

describe("tenants and roles", () => {
  it("shows the workspace of the key when the server has several tenants", async () => {
    render(
      <App api={fakeApi({ systemStatus: vi.fn().mockResolvedValue(MULTI_TENANT), whoami: vi.fn().mockResolvedValue(MEMBER) })} />,
    );
    expect(await screen.findByText("acme")).toBeInTheDocument();
    expect(screen.getByText(/Workspace:/)).toBeInTheDocument();
  });

  it("does not ask a member key for the server-wide counters", async () => {
    const metrics = vi.fn();
    render(
      <App
        api={fakeApi({
          systemStatus: vi.fn().mockResolvedValue(MULTI_TENANT),
          whoami: vi.fn().mockResolvedValue(MEMBER),
          metrics,
        })}
      />,
    );
    await screen.findByText("acme");
    await openTab("Operations");
    expect(await screen.findByText("Counters need the operator key")).toBeInTheDocument();
    expect(screen.getByText(/belongs to the workspace “acme”/)).toBeInTheDocument();
    expect(metrics).not.toHaveBeenCalled();
    // The providers do not depend on the tenant and stay visible.
    expect(screen.getByRole("heading", { name: "Model providers" })).toBeInTheDocument();
  });

  it("disables evaluation runs and hides re-indexing for a member key", async () => {
    const reindexStatus = vi.fn();
    render(
      <App
        api={fakeApi({
          systemStatus: vi.fn().mockResolvedValue(MULTI_TENANT),
          whoami: vi.fn().mockResolvedValue(MEMBER),
          reindexStatus,
        })}
      />,
    );
    await screen.findByText("acme");
    await openTab("Evaluation");
    expect(await screen.findByRole("button", { name: /Evaluate this instance/ })).toBeDisabled();
    await openTab("Documents");
    expect((await screen.findAllByText("Aldervale Travel Policy")).length).toBeGreaterThan(0);
    expect(reindexStatus).not.toHaveBeenCalled();
  });

  it("names the pages of a document that were not searched", async () => {
    const scanned = { ...readyDocument("doc_bbbbbbbbbbbbbbbbbbbb", "Classification Guide", "guide.pdf"), pages_without_text: [2, 3] };
    render(<App api={fakeApi({ listDocuments: vi.fn().mockResolvedValue(documentPage([scanned])) })} />);
    await openTab("Documents");
    expect(await screen.findByText(/Not searched: pages 2–3 have no/)).toBeInTheDocument();
    expect(screen.getByText(/scanned image that OCR did not read/)).toBeInTheDocument();
  });

  it("says why pages were not searched and which pages were read by OCR", async () => {
    const scanned = {
      ...readyDocument("doc_cccccccccccccccccccc", "Sterilisation Records", "records.pdf"),
      pages_without_text: [5],
      unsearched_reason: "OCR could not read 1 page(s) reliably (confidence below 0.80 or no text found).",
      ocr_pages: [2, 3, 4],
    };
    render(<App api={fakeApi({ listDocuments: vi.fn().mockResolvedValue(documentPage([scanned])) })} />);
    await openTab("Documents");
    expect(await screen.findByText(/OCR could not read 1 page\(s\) reliably/)).toBeInTheDocument();
    expect(screen.getByText(/Read by OCR: pages 2–4/)).toBeInTheDocument();
  });
});

describe("pageList", () => {
  it("collapses runs and shortens long lists", () => {
    expect(pageList([4])).toBe("page 4");
    expect(pageList([7, 2, 5, 6])).toBe("pages 2, 5–7");
    expect(pageList([])).toBe("");
    expect(pageList(Array.from({ length: 30 }, (_, index) => index * 2 + 1))).toMatch(/, …$/);
  });
});
