"""Application configuration, loaded from environment variables (prefix ``GROUNDEDAI_``).

All settings have safe local defaults: the application runs without any model
download, API key or external service. Once the two small local models are
downloaded (``groundedai models download``), it searches and answers by meaning
(see ``quality``).
"""

from __future__ import annotations

import enum
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

EmbeddingProviderName = Literal["hashing", "onnx", "sentence-transformers", "ollama"]
GenerationProviderName = Literal["extractive-demo", "ollama", "huggingface-local"]
RerankerName = Literal["none", "cross-encoder"]
RetrievalMode = Literal["lexical", "dense", "hybrid"]
FusionMethod = Literal["rrf", "weighted"]
Quality = Literal["auto", "full", "light"]

# What quality="full" changes, for every setting that is not set explicitly. The values were
# chosen together on the development datasets (docs/EVALUATION.md); "light" keeps the defaults
# of the fields, which need no model.
FULL_QUALITY: dict[str, Any] = {
    "pdf_engine": "pdfium",
    "chunk_boundaries": "sentence",
    "embedding_provider": "onnx",
    "reranker": "cross-encoder",
    "candidate_k": 50,
    "top_k": 8,
    "focus_query": True,
    "search_each_part": True,
    "collapse_copies": True,
    "rerank_with_title": True,
    "complete_passages": True,
    "extractive_relevance": "v5",
    "answer_min_score": 0.3,
    "max_context_chars": 16000,
}

_PACKAGE_DIR = Path(__file__).resolve().parents[1]
_REPO_ROOT = _PACKAGE_DIR.parents[1]


def default_base_dir() -> Path:
    """Repository root for a source checkout, otherwise the working directory."""
    if (_REPO_ROOT / "backend" / "pyproject.toml").is_file():
        return _REPO_ROOT
    return Path.cwd()


class Environment(enum.StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="GROUNDEDAI_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- runtime ---------------------------------------------------------
    env: Environment = Environment.DEVELOPMENT
    log_level: str = "INFO"
    log_json: bool = True
    log_query_text: bool = Field(
        default=False, description="Log question text. Off by default to avoid logging user data."
    )

    quality: Quality = Field(
        default="auto",
        description=(
            "Which pipeline reads, searches and answers: 'full' works by meaning with two small "
            "local models (about 225 MB on disk; see 'groundedai models download'); 'light' "
            "works by shared words and needs no model; 'auto' (default) is 'full' when the "
            "models are downloaded and 'light' otherwise. Any setting given explicitly wins. "
            "Documents keep the settings they were indexed with: re-index them after a change."
        ),
    )

    # --- storage ---------------------------------------------------------
    data_dir: Path = Field(default_factory=lambda: default_base_dir() / "data")
    database_url: str | None = Field(
        default=None, description="SQLAlchemy URL. Defaults to SQLite in data_dir."
    )
    auto_migrate: bool = True
    frontend_dist: Path | None = None

    # --- embeddings ------------------------------------------------------
    embedding_provider: EmbeddingProviderName = "hashing"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dim: int = Field(default=384, ge=8, le=4096)
    embedding_batch_size: int = Field(default=32, ge=1, le=512)
    embedding_query_prefix: str = ""
    hf_offline: bool = Field(
        default=True,
        description="Never download Hugging Face models implicitly; use the local cache only.",
    )
    model_runtime: Literal["onnx", "sentence-transformers"] = Field(
        default="onnx",
        description=(
            "How cross-encoders (reranking, answer scoring) run: 'onnx' (ONNX Runtime with the "
            "pinned files from 'groundedai models download'; no PyTorch) or "
            "'sentence-transformers' (the optional ML extra with PyTorch)."
        ),
    )
    models_dir: Path | None = Field(
        default=None,
        description="Where 'groundedai models download' puts ONNX models (default: "
        "data_dir/models).",
    )

    # --- chunking --------------------------------------------------------
    chunk_size: int = Field(default=800, ge=100, le=8000)
    chunk_overlap: int = Field(default=120, ge=0, le=2000)
    text_cleanup: Literal["v1", "v2"] = Field(
        default="v2",
        description=(
            "PDF text preparation: v2 (default) expands ligatures, joins words hyphenated at "
            "line breaks and removes running headers, footers and page numbers; v1 keeps the "
            "extracted text as it is (the behaviour before 2026-11). Documents keep the version "
            "they were indexed with; re-ingest them after changing it."
        ),
    )

    pdf_engine: Literal["pdfium", "pypdf"] = Field(
        default="pypdf",
        description=(
            "PDF text engine: pdfium (PDFium, the engine of Chrome: fast, few spurious spaces "
            "inside words, footnote markers written as superscripts so they are not read as part "
            "of a number) or pypdf (default; pure Python; the in-browser demo uses it). Documents "
            "keep the engine they were indexed with; re-index them after changing it."
        ),
    )

    chunk_boundaries: Literal["line", "sentence"] = Field(
        default="line",
        description=(
            "Where a chunk may end inside a paragraph: line (default; at any line break, as "
            "before 2026-12) or sentence (at the end of a sentence first, then of a line). PDF "
            "text breaks lines in mid-sentence, so with 'line' a chunk often ends inside a "
            "sentence and an extractive answer can quote only part of it. Documents keep the "
            "boundaries they were indexed with."
        ),
    )

    ocr: Literal["auto", "off"] = Field(
        default="auto",
        description=(
            "OCR for PDF pages without a text layer (scanned pages): auto (default; read them "
            "with OCR when the 'ocr' extra is installed and the OCR model downloaded) or off. "
            "OCR text is marked as such in documents and answers; pages it cannot read "
            "reliably are listed as not searched."
        ),
    )
    ocr_model: Literal["ocr-latin", "ocr-en"] = Field(
        default="ocr-latin",
        description=(
            "OCR recognition model: ocr-latin (English and other languages written in the "
            "Latin alphabet) or ocr-en (English only)."
        ),
    )
    ocr_dpi: int = Field(default=200, ge=72, le=400, description="Resolution pages are read at.")
    ocr_max_pages: int = Field(
        default=50,
        ge=0,
        description="Scanned pages read by OCR per document; further pages are not searched.",
    )
    ocr_min_confidence: float = Field(
        default=0.8,
        ge=0.0,
        le=1.0,
        description=(
            "Mean recognition confidence a page read by OCR must reach; below it the page is "
            "listed as not searched instead of contributing doubtful text."
        ),
    )

    # --- retrieval -------------------------------------------------------
    retrieval_mode: RetrievalMode = "hybrid"
    fusion: FusionMethod = "rrf"
    rrf_k: int = Field(default=60, ge=1)
    hybrid_alpha: float = Field(
        default=0.5, ge=0.0, le=1.0, description="Weight of the dense signal in fusion."
    )
    top_k: int = Field(default=5, ge=1, le=50)
    candidate_k: int = Field(default=20, ge=1, le=200)
    reranker: RerankerName = "none"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    rerank_candidates: int = Field(default=20, ge=1, le=200)
    focus_query: bool = Field(
        default=False,
        description=(
            "Search for what the question asks, without the numbers of the searched documents "
            "('Under MDCG 2020-3, ...'), which only title pages and scope paragraphs repeat."
        ),
    )
    search_each_part: bool = Field(
        default=False,
        description=(
            "Search for each part of a question that asks several things, and take the best "
            "passages of each part in turn."
        ),
    )
    collapse_copies: bool = Field(
        default=False,
        description=(
            "A passage that two documents share (two editions of one text) takes one place among "
            "the top_k passages; up to 4 such copies are listed in addition."
        ),
    )
    rerank_with_title: bool = Field(
        default=False,
        description=(
            "Give the reranker each passage with the title of its document, so that a list item "
            "is ranked for what its document is about."
        ),
    )
    complete_passages: bool = Field(
        default=False,
        description=(
            "Extend a retrieved passage that cuts a list or a sentence into the neighbouring "
            "chunk, so a list is read with its introduction and all its items."
        ),
    )

    # --- generation ------------------------------------------------------
    generation_provider: GenerationProviderName = "extractive-demo"
    extractive_matching: Literal["exact", "prefix"] = Field(
        default="prefix",
        description=(
            "Extractive generator: 'prefix' (default) also counts another form of a question "
            "word (reauthenticated / reauthentication); 'exact' counts a word only when a "
            "sentence has the same word (the behaviour before 2026-11)."
        ),
    )
    extractive_relevance: Literal["v1", "v2", "v3", "v4", "v5"] = Field(
        default="v4",
        description=(
            "Extractive generator: 'v1' scores a sentence by the share of the question's words it "
            "contains; 'v2' leaves out words of the documents' own titles (every passage of a "
            "document is about its title) and abstains when a remaining question word is in no "
            "retrieved passage; 'v3' also leaves out function words and framing verbs "
            "('whose', 'without', 'make', 'regarded') and matches 'IP' to 'IP65'; 'v4' "
            "(default) also matches another inflection of a word ('paid' / 'pay'), refuses only "
            "when a specific or asked-for word or a third of the asked words is missing, scores "
            "sentences on the asked words, skips questions and fragments, and carries the items "
            "of a list and a following condition with a selected sentence; 'v5' chooses "
            "sentences and decides whether to answer by meaning, with a cross-encoder "
            "(answer_scorer_model), answers each part of a multi-part question, and refuses "
            "when no sentence scores answer_min_score or a code or acronym asked about is in no "
            "passage. The relevance warning on language-model answers follows the same version "
            "(v1 uses v2's, v5 uses v4's)."
        ),
    )
    answer_scorer_model: str = Field(
        default="cross-encoder/ms-marco-MiniLM-L-6-v2",
        description="Cross-encoder that scores answer sentences (extractive relevance v5).",
    )
    answer_list_max_chars: int = Field(
        default=1700,
        ge=300,
        le=8000,
        description=(
            "Relevance v5: the most characters of a list or numbered procedure quoted with an "
            "answer. The default is chunk_size (800) plus the 900 characters a passage is "
            "completed by, so a list that a passage holds is quoted whole."
        ),
    )
    answer_min_score: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description=(
            "Relevance v5: the lowest score (0 to 1) at which a sentence is taken to answer a "
            "question; below it the part is not answered."
        ),
    )
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:1.5b"
    hf_generation_model: str = "Qwen/Qwen2.5-0.5B-Instruct"
    generation_timeout_s: float = Field(default=120.0, gt=0)
    max_new_tokens: int = Field(default=384, ge=16, le=4096)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    max_context_chars: int = Field(default=6000, ge=500, le=200_000)
    prompt_version: Literal["answer-v1", "answer-v2"] = Field(
        default="answer-v2",
        description="Answer prompt; answer-v1 reproduces the reports published before 2026-10-13.",
    )
    conflict_check: Literal[
        "figures-v1", "disagreement-v1", "disagreement-v2", "disagreement-v3"
    ] = Field(
        default="disagreement-v3",
        description=(
            "Check for passages that disagree. disagreement-v3 (default) finds differences "
            "between versions of the same document (values and SHALL/SHOULD/MAY wording) and "
            "leaves other pairs to disagreement-v1; figures-v1 reproduces the reports published "
            "on 2026-10-13; disagreement-v2 compares ranges as a whole and tells validity dates "
            "from edit dates."
        ),
    )
    claim_check: Literal["claims-v1", "claims-v2"] = Field(
        default="claims-v1",
        description=(
            "Check of the answer's statements; claims-v2 adds separate evidence, citation and "
            "answers-the-question results (opt-in). The verdict field means the same in both."
        ),
    )
    claim_detail_check: Literal["off", "on", "v1"] = Field(
        default="off",
        description=(
            "Optional added-detail rule. 'on' (or 'v1', the name recorded in reports of "
            "2026-11-13/14): a statement that matches a passage but contains two or more "
            "consecutive words that no retrieved passage states counts as partly found. Off by "
            "default since 2026-11-15: on the protected test claims it flagged more correct "
            "statements and caught no more unsupported ones."
        ),
    )

    @property
    def claim_detail_check_enabled(self) -> bool:
        return self.claim_detail_check != "off"

    unverified_answers: Literal["label", "withhold"] = Field(
        default="label",
        description=(
            "What to do when no statement of the answer matches a retrieved passage: 'label' "
            "returns it marked as unverified; 'withhold' returns insufficient_evidence and puts "
            "the model's text in unverified_answer."
        ),
    )
    max_concurrent_generations: int = Field(default=2, ge=1, le=64)
    generation_queue_timeout_s: float = Field(default=5.0, ge=0)

    # --- input limits ----------------------------------------------------
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)
    max_pdf_pages: int = Field(default=300, ge=1)
    max_document_chars: int = Field(default=2_000_000, ge=1000)
    max_parse_seconds: float = Field(
        default=120.0,
        gt=0,
        description="Time limit for extracting a PDF's text, checked after each page.",
    )
    max_question_chars: int = Field(default=1000, ge=10, le=10_000)

    # --- security --------------------------------------------------------
    api_key: SecretStr | None = Field(
        default=None,
        description=(
            "Operator (admin) key. It owns the 'default' tenant and may also use the operator "
            "endpoints (metrics, bulk re-indexing, evaluation runs)."
        ),
    )
    tenant_api_keys: SecretStr | None = Field(
        default=None,
        description=(
            "Member keys, comma-separated 'tenant=key' or 'tenant=sha256:<64 hex digits>' "
            "entries. A member key sees only its own tenant's documents and cannot use the "
            "operator endpoints. Several keys may share one tenant."
        ),
    )
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )
    trusted_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=list,
        description=(
            "Without an API key, host names (besides localhost, 127.0.0.1 and ::1) the server "
            "answers to, comma-separated; other Host headers are refused (DNS rebinding). Not "
            "checked when an API key is set."
        ),
    )
    rate_limit_enabled: bool = True
    rate_limit_query_per_minute: int = Field(default=30, ge=1)
    rate_limit_upload_per_minute: int = Field(default=10, ge=1)
    rate_limit_read_per_minute: int = Field(
        default=240, ge=1, description="Listing, inspecting and deleting documents."
    )
    rate_limit_eval_per_hour: int = Field(default=6, ge=1)
    rate_limit_compare_per_minute: int = Field(
        default=6, ge=1, description="Edition comparisons (each reads two stored files again)."
    )
    max_concurrent_comparisons: int = Field(default=1, ge=1, le=16)
    rate_limit_auth_failures_per_minute: int = Field(
        default=20,
        ge=1,
        description="Requests with a missing or wrong API key, per client address.",
    )
    trust_forwarded_for: bool = Field(
        default=False,
        description="Use X-Forwarded-For for client identity. Enable only behind a trusted proxy.",
    )

    # --- evaluation ------------------------------------------------------
    evaluation_dir: Path = Field(default_factory=lambda: default_base_dir() / "evaluation")
    evaluation_dataset: str = "groundedai-synthetic-v1"

    @field_validator("cors_origins", "trusted_hosts", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @model_validator(mode="after")
    def _apply_quality(self) -> Settings:
        if self.quality_in_use == "full":
            for name, value in FULL_QUALITY.items():
                if name not in self.model_fields_set:
                    # Not through setattr: the field stays "not set by the user".
                    self.__dict__[name] = value
        return self

    @model_validator(mode="after")
    def _check_consistency(self) -> Settings:
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        # Parse once so that a malformed key list stops the start-up, not the first request.
        from groundedai.security.keys import parse_tenant_keys

        tenant_keys = parse_tenant_keys(
            self.tenant_api_keys.get_secret_value() if self.tenant_api_keys else ""
        )
        admin_key = self.api_key.get_secret_value() if self.api_key else ""
        if tenant_keys and not admin_key:
            raise ValueError(
                "GROUNDEDAI_TENANT_API_KEYS needs GROUNDEDAI_API_KEY (the operator key) as well"
            )
        if any(entry.matches(admin_key) for entry in tenant_keys):
            raise ValueError("A tenant key must differ from GROUNDEDAI_API_KEY")
        if self.env is Environment.PRODUCTION:
            if len(admin_key) < 24:
                raise ValueError(
                    "GROUNDEDAI_API_KEY (at least 24 characters) is required when "
                    "GROUNDEDAI_ENV=production"
                )
            short = [
                entry.tenant
                for entry in tenant_keys
                if entry.raw_length is not None and entry.raw_length < 24
            ]
            if short:
                raise ValueError(
                    "Tenant keys must have at least 24 characters in production "
                    f"(tenant(s): {', '.join(sorted(set(short)))})"
                )
            if "*" in self.cors_origins:
                raise ValueError("Wildcard CORS origins are not allowed in production")
        return self

    # --- derived values ----------------------------------------------------
    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{(self.data_dir / 'groundedai.db').as_posix()}"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def quality_in_use(self) -> Literal["full", "light"]:
        if self.quality != "auto":
            return self.quality
        from groundedai.models.registry import MODELS, missing_files

        needed = (MODELS["BAAI/bge-small-en-v1.5"], MODELS["cross-encoder/ms-marco-MiniLM-L-6-v2"])
        ready = not any(missing_files(self.resolved_models_dir, spec) for spec in needed)
        return "full" if ready else "light"

    @property
    def resolved_models_dir(self) -> Path:
        return self.models_dir or self.data_dir / "models"

    @property
    def auth_enabled(self) -> bool:
        return self.api_key is not None and bool(self.api_key.get_secret_value())

    @property
    def multi_tenant(self) -> bool:
        return bool(self.tenant_api_keys and self.tenant_api_keys.get_secret_value().strip())

    @property
    def dataset_dir(self) -> Path:
        return self.evaluation_dir / "datasets" / self.evaluation_dataset

    @property
    def published_reports_dir(self) -> Path:
        return self.evaluation_dir / "reports" / "published"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
