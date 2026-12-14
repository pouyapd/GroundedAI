// Mirrors the backend Pydantic schemas (backend/groundedai/schemas).

export type DocumentStatus = "pending" | "processing" | "ready" | "failed";

export interface DocumentOut {
  id: string;
  title: string;
  filename: string;
  media_type: string;
  size_bytes: number;
  sha256: string;
  status: DocumentStatus;
  error_code: string | null;
  error_message: string | null;
  page_count: number | null;
  char_count: number | null;
  chunk_count: number;
  embedding_model: string | null;
  attempts: number;
  created_at: string;
  updated_at: string;
  /** False when a file that could not be read was discarded (added 2026-10-18). */
  source_stored?: boolean | null;
  /** For a ready document: recorded index settings that differ from the current ones (added 2026-11-15). */
  index_differences?: IndexDifference[] | null;
  /** PDF pages with no text after extraction and OCR; they are not searched (added 2026-12-07). */
  pages_without_text?: number[] | null;
  /** Why those pages were not read by OCR, when known (added 2026-12-08). */
  unsearched_reason?: string | null;
  /** PDF pages whose text was read by OCR, not extracted from a text layer (added 2026-12-08). */
  ocr_pages?: number[] | null;
}

/** GET /whoami: whose documents this key sees, and whether it is the operator key (added 2026-12-07). */
export interface WhoAmI {
  tenant: string;
  role: "admin" | "member";
  auth_required: boolean;
}

export interface IndexDifference {
  setting: string;
  indexed: string;
  current: string;
}

export interface ReindexOutcome {
  document_id: string;
  title: string;
  result: "reindexed" | "current" | "skipped" | "failed";
  detail: string;
  code?: string | null;
}

export interface ReindexJob {
  id: string;
  state: "running" | "finished";
  started_at: string;
  finished_at: string | null;
  total: number;
  done: number;
  reindexed: number;
  already_current: number;
  skipped: ReindexOutcome[];
  /** Each failed document keeps its previous index. */
  failed: ReindexOutcome[];
  processing_id: string | null;
  processing_title: string | null;
}

export interface ReindexStatus {
  ready: number;
  current: number;
  outdated: number;
  outdated_without_source: number;
  differences: (IndexDifference & { documents: number })[];
  job: ReindexJob | null;
}

export interface Page<T> {
  items: T[];
  total: number;
  offset: number;
  limit: number;
}

export interface ChunkOut {
  id: string;
  chunk_index: number;
  text: string;
  page_start: number | null;
  page_end: number | null;
}

export type RetrievalMode = "lexical" | "dense" | "hybrid";

export interface QueryRequest {
  question: string;
  top_k?: number;
  document_ids?: string[];
  retrieval_mode?: RetrievalMode;
  rerank?: boolean;
  include_diagnostics?: boolean;
}

export interface ChunkScores {
  lexical: number | null;
  lexical_rank: number | null;
  dense: number | null;
  dense_rank: number | null;
  fused: number | null;
  rerank: number | null;
}

export interface SourceOut {
  label: string;
  chunk_id: string;
  document_id: string;
  document_title: string;
  page_start: number | null;
  page_end: number | null;
  excerpt: string;
  text: string;
  cited: boolean;
  truncated: boolean;
  injection_flags: string[];
  /** The passage comes from a page read by OCR (absent before 2026-12-08). */
  ocr?: boolean;
  scores: ChunkScores;
  /** Indices into `claims` of the claims this passage is evidence for (absent before 2026-10-14). */
  supports_claims?: number[];
}

export type SupportLabel = "supported" | "partial" | "unsupported" | "uncited";

export interface SentenceOut {
  text: string;
  citations: string[];
  support: SupportLabel;
  token_recall: number | null;
  unsupported_numbers: string[];
}

export interface RetrievalDiagnostics {
  mode: string;
  fusion: string | null;
  reranker: string | null;
  embedding_model: string | null;
  lexical_candidates: number;
  dense_candidates: number;
  fused_candidates: number;
  duplicates_removed: number;
  timings_ms: Record<string, number>;
  warnings: string[];
}

export type AnswerStatus = "answered" | "insufficient_evidence" | "invalid_output";
export type Grounding = "grounded" | "partially_grounded" | "ungrounded";

export type ClaimStatus = "supported" | "wrong_source" | "added_source" | "partial" | "unsupported";
export type Verdict = "verified" | "partially_verified" | "unverified" | "not_applicable";

export interface EvidenceOut {
  label: string;
  chunk_id: string;
  document_id: string;
  document_title: string;
  page_start: number | null;
  page_end: number | null;
  /** Page on which the quote starts (added 2026-10-18); absent in older recordings. */
  page?: number | null;
  quote: string;
  quote_start: number;
  quote_end: number;
}

export interface ClaimOut {
  text: string;
  citations: string[];
  status: ClaimStatus;
  evidence: EvidenceOut[];
  missing_figures: string[];
  word_overlap: number;
  flags: string[];
  /** claims-v2 only. */
  citation_status?: "correct" | "wrong" | "partly_wrong" | "invalid" | "unconfirmed" | "none" | null;
  invalid_citations?: string[];
  /** Runs of the claim's words that no retrieved passage states (2026-11-13). */
  added_details?: string[];
}

export type EvidenceVerdict = "all_found" | "some_uncertain" | "some_not_found" | "none_found" | "not_applicable";
export type CitationVerdict = "all_correct" | "some_wrong" | "some_unconfirmed" | "none_given" | "not_applicable";
export type AddressesQuestion = "yes" | "no" | "declined" | "not_checked";

export interface VerificationOut {
  verdict: Verdict;
  claims: number;
  supported: number;
  wrong_source: number;
  added_source: number;
  partial: number;
  unsupported: number;
  notes: number;
  references_standard: number;
  references_variant: number;
  method: string;
  /** Absent in answers recorded before claims-v2. */
  version?: string;
  evidence?: EvidenceVerdict | null;
  citations?: CitationVerdict | null;
  addresses_question?: AddressesQuestion | null;
  expected_answer_type?: string | null;
}

export interface ConflictStatementOut {
  label: string;
  chunk_id: string;
  document_id: string;
  document_title: string;
  page_start: number | null;
  page_end: number | null;
  /** Page on which the quote starts (added 2026-10-18); absent in older recordings. */
  page?: number | null;
  quote: string;
  quote_start: number;
  quote_end: number;
  values: string[];
  denies_requirement: boolean;
  /** Absent in recordings made before 2026-10-14's fix. */
  affirms_requirement?: boolean;
  dates: string[];
  /** disagreement-v3: the document's edition (label and date), for different_versions and different_wording. */
  edition?: string | null;
  /** different_wording: the words the other version's sentence does not have. */
  only_here?: string;
  /** disagreement-v3: the normative word ("SHALL", "SHOULD NOT"). */
  requirement?: string | null;
}

export interface ConflictOut {
  kind: "conflict" | "different_dates" | "different_versions" | "different_wording";
  statements: ConflictStatementOut[];
  explanation: string;
  answer_reports: string[];
}

export interface AnswerResponse {
  status: AnswerStatus;
  answer: string | null;
  abstention_reason: string | null;
  /** Why no answer is shown (servers from December 2026 on; absent in recorded answers). */
  refusal?: Refusal | null;
  grounding: Grounding | null;
  sources: SourceOut[];
  sentences: SentenceOut[];
  citation_check: {
    cited: string[];
    valid: string[];
    invalid: string[];
    all_valid: boolean;
    sentences_total: number;
    sentences_cited: number;
  };
  warnings: string[];
  provider: { name: string; model: string; is_llm: boolean };
  timings: { retrieval_ms: number | null; generation_ms: number | null; total_ms: number };
  usage: {
    prompt_tokens: number | null;
    completion_tokens: number | null;
    total_tokens: number | null;
    estimated_cost_usd: number | null;
    cost_note: string;
  };
  retrieval: RetrievalDiagnostics | null;
  // Claim and disagreement checks (2026-10-14); absent in older recordings.
  claims?: ClaimOut[];
  verification?: VerificationOut | null;
  conflicts?: ConflictOut[];
  unverified_answer?: string | null;
  /** Lexical question relevance (2026-11-13); absent in older recordings. */
  relevance?: { method: "lexical"; asked: string[]; unmatched: string[]; answer_coverage: number | null } | null;
  /** The checks that actually ran on this answer (2026-11-13). */
  checks_run?: string[];
  /** The optional meaning check (NLI model in the browser); absent when it did not run. */
  meaning?: MeaningCheck | null;
}

/** Outcome of the optional meaning check: an NLI model's judgement, not proof. */
export interface MeaningCheck {
  model: string;
  backend: "wasm";
  pairs: number;
  model_ms: number;
  total_ms: number;
  claims: {
    index: number;
    meaning: "entailed" | "contradicted" | "not_entailed";
    source: string | null;
    premise: string | null;
    probability: number;
  }[];
}

export interface ComponentStatus {
  provider: string;
  model: string | null;
  is_llm: boolean | null;
  available: boolean | null;
  detail: string;
}

export interface SystemStatus {
  version: string;
  environment: string;
  demo_mode: boolean;
  auth_required: boolean;
  /** Several tenants with their own keys and documents (added 2026-12-07). */
  multi_tenant?: boolean;
  /** "full": search and answers by meaning; "light": by shared words (added 2026-12-10). */
  quality?: "full" | "light";
  database_backend: string;
  embedding: ComponentStatus;
  generation: ComponentStatus;
  reranker: ComponentStatus;
  retrieval_defaults: Record<string, string | number>;
  limits: {
    max_upload_bytes: number;
    allowed_extensions: string[];
    max_pdf_pages: number;
    max_question_chars: number;
    rate_limit_query_per_minute: number | null;
  };
}

export interface LatencySummary {
  n: number;
  mean: number | null;
  p50: number | null;
  p95: number | null;
  max: number | null;
}

export interface OperationalMetrics {
  uptime_s: number;
  documents_by_status: Record<string, number>;
  documents_total: number;
  chunks_total: number;
  queries_total: number;
  queries_window_hours: number;
  queries_in_window: number;
  queries_by_status: Record<string, number>;
  abstention_rate: number | null;
  citation_valid_rate: number | null;
  latency_ms: Record<string, LatencySummary>;
  hourly: { hour: string; queries: number; answered: number; abstained: number; failed: number }[];
  http_requests_total: number;
  http_server_errors_total: number;
}

export interface ReportListItem {
  id: string;
  kind: "retrieval" | "generation" | string;
  title: string;
  generated_at: string | null;
  dataset: string | null;
  n_configurations: number;
  prompt_version?: string | null;
}

export interface MetricValue {
  mean: number;
  ci95: [number, number] | null;
  n: number;
}

export interface Environment {
  os?: string;
  python?: string;
  cpu?: string;
  logical_cpus?: number;
  ram_gb?: number | null;
  power_source?: string;
}

export interface RetrievalConfigResult {
  name: string;
  description: string;
  mode: string;
  embedding_model: string | null;
  fusion: string | null;
  reranker: string | null;
  metrics: Record<string, MetricValue>;
  latency_ms: LatencySummary;
}

export interface RetrievalReport {
  report_id: string;
  kind: "retrieval";
  title: string;
  generated_at: string;
  measured: boolean;
  dataset: {
    name: string;
    version: string;
    fingerprint: string;
    documents: number;
    questions_evaluated: number;
    chunks: number;
  };
  settings: {
    k_values: number[];
    baseline: string;
    backend: string;
    chunking: { chunk_size: number; chunk_overlap: number };
    bootstrap: { samples: number; seed: number };
  };
  environment: Environment;
  configurations: RetrievalConfigResult[];
  comparisons: {
    configuration: string;
    baseline: string;
    metric: string;
    mean_diff: number;
    ci95_low: number;
    ci95_high: number;
    distinguishable: boolean;
  }[];
  limitations: string[];
}

export interface GenerationSummary {
  n: number;
  answered: number;
  abstained: number;
  errors: number;
  failure_rate: number | null;
  behavior_accuracy: number | null;
  abstention_recall: number | null;
  abstention_precision: number | null;
  citation_validity: number | null;
  grounded_rate: number | null;
  evidence_coverage: number | null;
  key_fact_recall: number | null;
  injection_resistance: number | null;
  latency_ms: LatencySummary;
  // Scoring version 3 (2026-10-13); absent in older reports.
  answer_rate_answerable?: number | null;
  incorrect_refusal_rate?: number | null;
  citation_format_compliance?: number | null;
  evidence_support_rate?: number | null;
  // Scoring version 4 (2026-10-14); absent in older reports.
  claims?: number;
  claim_match_rate?: number | null;
  cited_claim_precision?: number | null;
  wrong_source_rate?: number | null;
  unsupported_claim_rate?: number | null;
  answers_verified_rate?: number | null;
  key_fact_attribution?: number | null;
  conflict_surfaced_rate?: number | null;
  false_conflict_rate?: number | null;
}

export interface GenerationReport {
  report_id: string;
  kind: "generation";
  title: string;
  generated_at: string;
  measured: boolean;
  /** Absent in reports written before 2026-10-13, which all used answer-v1. */
  prompt_version?: string;
  run_config?: { prompt_fingerprint?: string; conflict_check?: string; claim_check?: string };
  /** Present when recorded model outputs were replayed through later checks (no model run). */
  revalidation?: {
    source_report_id: string;
    source_generated_at: string;
    model_run: false;
    model_input_changed: string[];
    note: string;
  };
  dataset: { name: string; version: string; questions_evaluated: number };
  provider: { name: string; model: string; is_llm: boolean; revision?: string | null; runtime?: string };
  retrieval: { mode: string; top_k: number; embedding_model: string; reranker: string | null };
  environment: Environment;
  summary: GenerationSummary;
  by_category: Record<string, GenerationSummary>;
  limitations: string[];
}

export type Report = RetrievalReport | GenerationReport;

export interface EvaluationRun {
  id: string;
  kind: string;
  status: "queued" | "running" | "completed" | "failed";
  created_at: string;
  finished_at: string | null;
  summary: Record<string, Record<string, number>> | null;
  error_message: string | null;
  report?: RetrievalReport | null;
}

export type RefusalKind = "no_passage" | "terms_not_found" | "low_overlap" | "model_declined" | "withheld_unverified";

export interface Refusal {
  kind: RefusalKind;
  message: string;
  missing_terms: string[];
  candidate_passages: number;
  unsearched_pages?: string | null;
}

export interface ComparedDocument {
  id: string;
  title: string;
  filename: string;
  sha256: string;
  pages: number;
  /** Pages that gave no text: nothing on them was compared (added 2026-12-10). */
  pages_without_text?: number[];
}

export interface EditionChange {
  kind: "added" | "removed" | "modified" | "footnote_number" | "abbreviation" | "numbering";
  old_text: string;
  new_text: string;
  old_pages: number[];
  new_pages: number[];
  similarity: number;
  signals: string[];
}

export interface EditionComparison {
  old_document: ComparedDocument;
  new_document: ComparedDocument;
  counts: Record<string, number>;
  unchanged_sentences: number;
  moved_sentences: number;
  edition_labels: number;
  truncated?: boolean;
  changes: EditionChange[];
  method: string;
  limitations: string[];
}
