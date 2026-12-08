import type { AnswerResponse, DocumentOut } from "../api/types";

/** What a reviewer decided about one quoted passage. Kept in this page only, and in the export. */
export type ReviewState = "not_reviewed" | "confirmed" | "rejected" | "needs_expert";

export const REVIEW_LABELS: Record<ReviewState, string> = {
  not_reviewed: "Not reviewed",
  confirmed: "Confirmed: the quote supports the answer",
  rejected: "Rejected: the quote does not support it",
  needs_expert: "Needs review by a qualified person",
};

export interface SourceReview {
  state: ReviewState;
  note: string;
}

export const DECISION_SUPPORT_NOTICE =
  "Decision support only. GroundedAI quotes the supplied documents; it does not decide compliance. " +
  "A qualified person must review the evidence and its context.";

export interface EvidenceRecord {
  record_version: 1;
  tool: { name: "GroundedAI"; version: string | null; generator: string; model: string | null; is_llm: boolean };
  created_at: string;
  reviewer: string;
  question: string;
  scope: string;
  status: AnswerResponse["status"];
  answer: string | null;
  refusal: string | null;
  checks_run: string[];
  warnings: string[];
  passages: {
    label: string;
    cited: boolean;
    document_title: string;
    document_id: string;
    file_name: string | null;
    document_sha256: string | null;
    pages: string;
    quote: string;
    review: ReviewState;
    note: string;
  }[];
  notice: string;
}

function pages(start: number | null, end: number | null): string {
  if (start === null) return "unknown";
  return end !== null && end !== start ? `${start}-${end}` : String(start);
}

export function buildEvidenceRecord(input: {
  question: string;
  scope: string;
  response: AnswerResponse;
  reviews: Record<string, SourceReview>;
  reviewer: string;
  documents: DocumentOut[];
  toolVersion: string | null;
  now?: Date;
}): EvidenceRecord {
  const { response } = input;
  const byId = new Map(input.documents.map((document) => [document.id, document]));
  return {
    record_version: 1,
    tool: {
      name: "GroundedAI",
      version: input.toolVersion,
      generator: response.provider.name,
      model: response.provider.model,
      is_llm: response.provider.is_llm,
    },
    created_at: (input.now ?? new Date()).toISOString(),
    reviewer: input.reviewer.trim(),
    question: input.question,
    scope: input.scope,
    status: response.status,
    answer: response.answer,
    refusal: response.refusal?.message ?? response.abstention_reason ?? null,
    checks_run: response.checks_run ?? [],
    warnings: response.warnings,
    passages: response.sources.map((source) => {
      const document = byId.get(source.document_id);
      const review = input.reviews[source.label] ?? { state: "not_reviewed", note: "" };
      return {
        label: source.label,
        cited: source.cited,
        document_title: source.document_title,
        document_id: source.document_id,
        file_name: document?.filename ?? null,
        document_sha256: document?.sha256 ?? null,
        pages: pages(source.page_start, source.page_end),
        quote: source.text,
        review: review.state,
        note: review.note.trim(),
      };
    }),
    notice: DECISION_SUPPORT_NOTICE,
  };
}

function quoteBlock(text: string): string {
  return text
    .split("\n")
    .map((line) => `> ${line}`)
    .join("\n");
}

/** The record as Markdown, for pasting into a case file or a review comment. */
export function evidenceRecordMarkdown(record: EvidenceRecord): string {
  const lines = [
    `# Evidence record`,
    ``,
    `- Question: ${record.question}`,
    `- Searched: ${record.scope}`,
    `- Created: ${record.created_at}${record.reviewer ? ` by ${record.reviewer}` : ""}`,
    `- Tool: GroundedAI${record.tool.version ? ` ${record.tool.version}` : ""} (${
      record.tool.is_llm ? `model ${record.tool.model ?? record.tool.generator}` : "quote-only mode, not an LLM"
    })`,
    `- Checks run: ${record.checks_run.join(", ") || "none"}`,
    ``,
    `## ${record.status === "answered" ? "Answer" : "No answer"}`,
    ``,
    record.answer ?? record.refusal ?? "",
    ``,
    `## Passages`,
  ];
  for (const passage of record.passages) {
    lines.push(
      ``,
      `### [${passage.label}] ${passage.document_title}, p. ${passage.pages}${passage.cited ? " (cited)" : ""}`,
      ``,
      `- File: ${passage.file_name ?? "unknown"}${passage.document_sha256 ? `, SHA-256 ${passage.document_sha256}` : ""}`,
      `- Review: ${REVIEW_LABELS[passage.review]}${passage.note ? `. Note: ${passage.note}` : ""}`,
      ``,
      quoteBlock(passage.quote),
    );
  }
  if (record.warnings.length > 0) {
    lines.push(``, `## Warnings`, ``, ...record.warnings.map((warning) => `- ${warning}`));
  }
  lines.push(``, `---`, ``, record.notice, ``);
  return lines.join("\n");
}
