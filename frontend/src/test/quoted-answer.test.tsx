import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { AnswerResponse, SourceOut } from "../api/types";
import { App } from "../App";
import { quotedStatements } from "../lib/quotedAnswer";
import { ANSWER, documentPage, fakeApi, readyDocument } from "./fixtures";

const BASE = ANSWER.sources[0] as SourceOut;
const LIST: SourceOut = {
  ...BASE,
  document_title: "Guide to changes",
  page_start: 10,
  page_end: 11,
  text: "Heading\nSignificant change:\nExamples:\n• removal of an alarm;\n• a new sensor.\nThe end.",
};
const OTHER: SourceOut = { ...BASE, label: "S2", document_id: "doc_y", document_title: "Other guide", page_start: 4, page_end: 4, text: "Changes are assessed case by case." };
const QUOTED: AnswerResponse = {
  ...ANSWER,
  answer:
    "Significant change: [S1]. Examples: [S1]. • removal of an alarm; [S1]. • a new sensor [S1]. Changes are assessed case by case [S2].",
  sources: [LIST, OTHER],
  warnings: [],
  claims: [
    {
      text: "x", citations: ["S1"], status: "supported", missing_figures: [], word_overlap: 1, flags: [],
      evidence: [{ label: "S1", chunk_id: "c", document_id: "doc_x", document_title: "Guide to changes", page_start: 10, page_end: 11, page: 11, quote: "• removal of an\nalarm;\n• a new sensor.", quote_start: 0, quote_end: 1 }],
    },
  ],
};

async function askWith(response: AnswerResponse, overrides = {}) {
  const api = fakeApi({ query: vi.fn().mockResolvedValue(response), ...overrides });
  render(<App api={api} />);
  await screen.findByLabelText("Search in");
  await userEvent.type(screen.getByLabelText("Question"), "What is a significant change?");
  await userEvent.click(screen.getByRole("button", { name: /Ask question/ }));
  return api;
}

afterEach(() => vi.restoreAllMocks());

describe("quotedStatements", () => {
  it("joins the sentences of one passage, keeps list items, and drops marks the document does not have", () => {
    const statements = quotedStatements(QUOTED);
    expect(statements?.map((item) => [item.source.label, item.page])).toEqual([["S1", 11], ["S2", 4]]);
    // The introduction is not in the evidence: it takes the page of the quote from its passage.
    expect(statements?.[0]?.lines).toEqual([
      { text: "Significant change:", item: false },
      { text: "Examples:", item: false },
      { text: "removal of an alarm;", item: true },
      { text: "a new sensor.", item: true },
    ]);
    expect(statements?.[1]?.lines).toEqual([{ text: "Changes are assessed case by case.", item: false }]);
  });

  it("is not used for a model's answer, nor when a sentence is not in its source", () => {
    expect(quotedStatements({ ...QUOTED, provider: { ...QUOTED.provider, is_llm: true } })).toBeNull();
    expect(quotedStatements({ ...QUOTED, answer: "Changes are banned [S2]." })).toBeNull();
    expect(quotedStatements({ ...QUOTED, answer: "Changes are assessed case by case [S2]. And more." })).toBeNull();
    expect(quotedStatements(ANSWER)).toBeNull();
  });
});

describe("a quote-only answer on the page", () => {
  it("shows each passage with its document and the quote's page, and opens that page", async () => {
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:x", revokeObjectURL: () => undefined }));
    const open = vi.spyOn(window, "open").mockReturnValue(null);
    const documentFile = vi.fn().mockResolvedValue(new Blob(["%PDF"], { type: "application/pdf" }));
    await askWith(QUOTED, { documentFile });
    const answer = (await screen.findByRole("heading", { name: "Answer" })).closest("section") as HTMLElement;
    expect(within(answer).getByText("a new sensor.").tagName).toBe("LI");
    expect(within(answer).getByText(", p. 11")).toBeInTheDocument();
    await userEvent.click(within(answer).getAllByRole("button", { name: "Open this page" })[0] as HTMLElement);
    await waitFor(() => expect(open).toHaveBeenCalledWith("blob:x#page=11", "_blank", "noopener"));
    // The passage card opens the page of the quote too, not the first page of the passage.
    expect(screen.getByRole("button", { name: "Open the document at p. 11" })).toBeInTheDocument();
  });

  it("asks for a review of the quoted passages and folds the others away", async () => {
    await askWith({ ...QUOTED, sources: [LIST, OTHER, { ...OTHER, label: "S3", cited: false }] });
    expect(await screen.findByLabelText("Review of S1")).toBeVisible();
    expect(screen.getByText(/Other retrieved passages, not quoted \(1\)/).closest("details")).not.toHaveAttribute("open");
  });
});

describe("documents still being read", () => {
  it("says that they are not searched yet", async () => {
    const reading = { ...readyDocument("doc_r", "New guide", "new.pdf"), status: "processing" as const };
    await askWith(QUOTED, {
      listDocuments: vi.fn().mockResolvedValue(documentPage([readyDocument("doc_x", "Guide", "guide.pdf"), reading])),
    });
    expect(screen.getByText("1 document is still being read and not searched yet.")).toBeInTheDocument();
  });
});
