import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "../App";
import type { DocumentOut, EditionComparison } from "../api/types";
import { comparisonCsv, comparisonMarkdown, suggestEditions } from "../lib/comparisonReport";
import { wordDiff } from "../lib/wordDiff";
import { documentPage, fakeApi, READY_DOCUMENTS } from "./fixtures";

const base = READY_DOCUMENTS[0] as DocumentOut;
const EDITIONS: DocumentOut[] = [
  { ...base, id: "doc_new", title: "MDCG 2099-1 Rev.1: Guidance on widgets, June 2101" },
  { ...base, id: "doc_other", title: "Travel Policy" },
  { ...base, id: "doc_old", title: "MDCG 2099-1: Guidance on widgets, March 2099" },
];

const RESULT: EditionComparison = {
  old_document: { id: "doc_old", title: "Old", filename: "old.pdf", sha256: "a".repeat(64), pages: 5, pages_without_text: [4] },
  new_document: { id: "doc_new", title: "New", filename: "new.pdf", sha256: "b".repeat(64), pages: 6, pages_without_text: [] },
  counts: { modified: 1, added: 1, removed: 0, footnote_number: 1, abbreviation: 0 },
  unchanged_sentences: 40,
  moved_sentences: 2,
  edition_labels: 1,
  changes: [
    {
      kind: "modified",
      old_text: "Incidents should be reported within 15 days.",
      new_text: "Incidents shall be reported within 10 days.",
      old_pages: [3],
      new_pages: [4],
      similarity: 0.7,
      signals: ["figures: 15 -> 10", "obligation wording: should -> shall"],
    },
    { kind: "added", old_text: "", new_text: "Updates are covered.", old_pages: [], new_pages: [5], similarity: 0, signals: [] },
    {
      kind: "footnote_number",
      old_text: "See the note 7.",
      new_text: "See the note 9.",
      old_pages: [2],
      new_pages: [2],
      similarity: 0.9,
      signals: [],
    },
  ],
  method: "Sentences aligned.",
  limitations: ["Textual comparison."],
};

beforeEach(() => {
  sessionStorage.clear();
  localStorage.clear();
  window.location.hash = "compare";
});

describe("the comparison page", () => {
  const api = (extra = {}) =>
    fakeApi({
      listDocuments: vi.fn().mockResolvedValue(documentPage(EDITIONS)),
      compareEditions: vi.fn().mockResolvedValue(RESULT),
      ...extra,
    });

  it("suggests two editions, shows what to check first, and names pages it could not read", async () => {
    const fake = api();
    render(<App api={fake} />);
    await waitFor(() => expect(screen.getByLabelText("Earlier edition")).toHaveValue("doc_old"));
    expect(screen.getByLabelText("Later edition")).toHaveValue("doc_new");
    const form = screen.getByRole("form", { name: "Choose two editions" });
    await userEvent.click(within(form).getByRole("button", { name: "Compare" }));
    expect(fake.compareEditions).toHaveBeenCalledWith("doc_old", "doc_new");
    expect(await screen.findByText("figures: 15 → 10")).toBeInTheDocument();
    expect(screen.getByText(/Old: page 4/)).toBeInTheDocument();
    expect(screen.queryByText("Updates are covered.")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "All changes (2)" }));
    expect(screen.getByText("Updates are covered.")).toBeInTheDocument();
    expect(screen.getByText("Not in this edition")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Numbering and abbreviations (1)" }));
    expect(screen.getByText("Footnote numbers only")).toBeInTheDocument();
  });

  it("opens the original at the page of the change", async () => {
    const documentFile = vi.fn().mockResolvedValue(new Blob(["%PDF"], { type: "application/pdf" }));
    const open = vi.spyOn(window, "open").mockReturnValue(null);
    URL.createObjectURL = vi.fn().mockReturnValue("blob:x");
    URL.revokeObjectURL = vi.fn();
    render(<App api={api({ documentFile })} />);
    await waitFor(() => expect(screen.getByLabelText("Earlier edition")).toHaveValue("doc_old"));
    const form = screen.getByRole("form", { name: "Choose two editions" });
    await userEvent.click(within(form).getByRole("button", { name: "Compare" }));
    await userEvent.click(await screen.findByRole("button", { name: "Open New at page 4" }));
    expect(documentFile).toHaveBeenCalledWith("doc_new");
    await waitFor(() => expect(open).toHaveBeenCalledWith("blob:x#page=4", "_blank", "noopener"));
  });

  it("is not offered where the deployment cannot compare", async () => {
    render(<App api={fakeApi()} />);
    const sections = await screen.findByRole("navigation", { name: "Sections" });
    expect(within(sections).queryByRole("button", { name: "Compare" })).not.toBeInTheDocument();
    expect(screen.getByText(/Comparing editions needs a GroundedAI server/)).toBeInTheDocument();
  });
});

describe("comparison helpers", () => {
  it("marks a changed power, which is not a footnote mark", () => {
    const marked = (a: string, b: string) => wordDiff(a, b).new.filter((part) => part.changed).map((part) => part.text.trim());
    expect(marked("about 10² cells", "about 10⁶ cells")).toEqual(["10⁶"]);
    expect(marked("an area of 5 m²", "an area of 5 m³")).toEqual(["m³"]);
    expect(marked("stored at -20 °C", "stored at 20 °C")).toEqual(["20"]);
    expect(marked("in 2027¹ only", "in 2027² only")).toEqual([]);
  });

  it("marks only the words that differ and keeps every character", () => {
    const diff = wordDiff("Report within 15 days¹ to us.", "Report within 10 days² to  us.");
    expect(diff.old.filter((part) => part.changed).map((part) => part.text.trim())).toEqual(["15"]);
    expect(diff.new.filter((part) => part.changed).map((part) => part.text.trim())).toEqual(["10"]);
    expect(diff.new.map((part) => part.text).join("")).toBe("Report within 10 days² to  us.");
  });

  it("suggests only documents with the same designation", () => {
    expect(suggestEditions(EDITIONS)?.map((doc) => doc.id)).toEqual(["doc_old", "doc_new"]);
    expect(suggestEditions([{ id: "1", title: "Travel Policy" }, { id: "2", title: "Travel Policy" }])).toBeNull();
  });

  it("exports both wordings with pages, and no cell a spreadsheet would run", () => {
    const markdown = comparisonMarkdown(RESULT, RESULT.changes, "All changes");
    expect(markdown).toContain("NOT compared, no text: page 4");
    expect(markdown).toContain("Earlier, page 3:");
    expect(markdown).toContain("> Incidents shall be reported within 10 days.");
    const change = { ...RESULT.changes[1]!, new_text: '=HYPERLINK("http://x")' };
    expect(comparisonCsv([change])).toContain(`"'=HYPERLINK(""http://x"")"`);
  });
});
