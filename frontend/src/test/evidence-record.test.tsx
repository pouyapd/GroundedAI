import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { App } from "../App";
import { buildEvidenceRecord, DECISION_SUPPORT_NOTICE, evidenceRecordMarkdown } from "../lib/evidenceRecord";
import { ANSWER, documentPage, fakeApi, readyDocument, READY_DOCUMENTS } from "./fixtures";

const DOC_X = { ...readyDocument("doc_x", "Travel Policy", "travel-policy.pdf"), sha256: "a".repeat(64) };

async function ask(api = fakeApi()) {
  render(<App api={api} />);
  await screen.findByLabelText("Search in");
  await userEvent.type(screen.getByLabelText("Question"), "What is the hotel limit?");
  await userEvent.click(screen.getByRole("button", { name: /Ask question/ }));
  return api;
}

afterEach(() => vi.restoreAllMocks());

describe("evidence record", () => {
  it("records the question, quotes, pages, file hash and each review decision", () => {
    const record = buildEvidenceRecord({
      question: "What is the hotel limit?",
      scope: "All ready documents",
      response: ANSWER,
      reviews: { S1: { state: "confirmed", note: "  checked p. 2  " } },
      reviewer: "  A. Reviewer ",
      documents: [DOC_X],
      toolVersion: "1.2.3",
      now: new Date("2026-12-08T10:00:00Z"),
    });
    expect(record.reviewer).toBe("A. Reviewer");
    expect(record.created_at).toBe("2026-12-08T10:00:00.000Z");
    expect(record.passages[0]).toMatchObject({
      label: "S1",
      cited: true,
      file_name: "travel-policy.pdf",
      document_sha256: "a".repeat(64),
      pages: "2",
      review: "confirmed",
      note: "checked p. 2",
    });
    // A passage nobody reviewed is recorded as not reviewed, and its unknown file stays unknown.
    expect(record.passages[1]).toMatchObject({ label: "S2", review: "not_reviewed", pages: "unknown", file_name: null });
    expect(record.notice).toBe(DECISION_SUPPORT_NOTICE);

    const markdown = evidenceRecordMarkdown(record);
    expect(markdown).toContain("- Question: What is the hotel limit?");
    expect(markdown).toContain("quote-only mode, not an LLM");
    expect(markdown).toContain("### [S1] Travel Policy, p. 2 (cited)");
    expect(markdown).toContain(`SHA-256 ${"a".repeat(64)}`);
    expect(markdown).toContain("> Accommodation. The hotel limit is €140 per night in capital cities.");
    expect(markdown).toContain("Review: Confirmed: the quote supports the answer. Note: checked p. 2");
    expect(markdown.trim().endsWith(DECISION_SUPPORT_NOTICE)).toBe(true);
  });

  it("records a refusal with its reason instead of an answer", () => {
    const refused = {
      ...ANSWER,
      status: "insufficient_evidence" as const,
      answer: null,
      refusal: {
        kind: "terms_not_found" as const,
        message: "The passages found do not mention: zeppelin.",
        missing_terms: ["zeppelin"],
        candidate_passages: 2,
        unsearched_pages: null,
      },
    };
    const record = buildEvidenceRecord({
      question: "Zeppelin limit?",
      scope: "All",
      response: refused,
      reviews: {},
      reviewer: "",
      documents: [],
      toolVersion: null,
    });
    const markdown = evidenceRecordMarkdown(record);
    expect(markdown).toContain("## No answer");
    expect(markdown).toContain("The passages found do not mention: zeppelin.");
  });

  it("exports the reviewed record from the answer page as JSON", async () => {
    const created: Blob[] = [];
    vi.spyOn(URL, "createObjectURL").mockImplementation((blob) => {
      created.push(blob as Blob);
      return "blob:record";
    });
    vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    await ask(fakeApi({ listDocuments: vi.fn().mockResolvedValue(documentPage([...READY_DOCUMENTS, DOC_X])) }));

    expect(await screen.findByRole("heading", { name: "Review and record the evidence" })).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Review of S1"), "confirmed");
    await userEvent.type(screen.getByLabelText("Reviewer"), "QA lead");
    await userEvent.click(screen.getByRole("button", { name: "Download record (JSON)" }));

    expect(await screen.findByText("Downloaded as JSON.")).toBeInTheDocument();
    const blob = created[0];
    if (!blob) throw new Error("no record was downloaded");
    const record = JSON.parse(await blob.text());
    expect(record.question).toBe("What is the hotel limit?");
    expect(record.reviewer).toBe("QA lead");
    expect(record.passages[0]).toMatchObject({ label: "S1", review: "confirmed", document_sha256: "a".repeat(64) });
  });
});

describe("open the document at the page", () => {
  it("opens the stored PDF at the passage's page", async () => {
    const pdf = new Blob(["%PDF-1.4"], { type: "application/pdf" });
    const documentFile = vi.fn().mockResolvedValue(pdf);
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:pdf");
    const open = vi.spyOn(window, "open").mockReturnValue(null);
    await ask(fakeApi({ documentFile }));

    await userEvent.click(await screen.findByRole("button", { name: "Open the document at p. 2" }));
    expect(documentFile).toHaveBeenCalledWith("doc_x");
    expect(open).toHaveBeenCalledWith("blob:pdf#page=2", "_blank", "noopener");
  });

  it("says so when the file cannot be fetched", async () => {
    await ask(fakeApi({ documentFile: vi.fn().mockRejectedValue(new Error("gone")) }));
    await userEvent.click(await screen.findByRole("button", { name: "Open the document at p. 2" }));
    expect(await screen.findByText("The original file could not be opened.")).toBeInTheDocument();
  });

  it("offers no open button when the API cannot serve files (static demo)", async () => {
    await ask(fakeApi());
    await screen.findByText("Cited sources");
    expect(screen.queryByRole("button", { name: /Open the document/ })).not.toBeInTheDocument();
  });
});
