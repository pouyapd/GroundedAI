"""Command-line interface: ``groundedai <command>``.

Commands work directly against the configured database (no server needed).
Evaluation commands build their own temporary indexes and never modify it.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from groundedai.core.config import Settings, get_settings
from groundedai.core.errors import GroundedAIError


def _print_json(data: Any) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False, default=str))


def _services(settings: Settings) -> Any:
    from groundedai.services.container import build_services

    return build_services(settings)


# --------------------------------------------------------------------- commands
def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run(
        "groundedai.main:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        reload=args.reload,
    )
    return 0


def cmd_migrate(_args: argparse.Namespace) -> int:
    from groundedai.persistence.migrate import upgrade_database

    settings = get_settings()
    upgrade_database(settings.resolved_database_url, settings.embedding_dim)
    print("Database is at the latest migration.")
    return 0


def expand_paths(raw_paths: list[str]) -> list[Path]:
    """Files as given, plus the supported files inside any directory (sorted, not recursive)."""
    from groundedai.ingestion.validation import MEDIA_TYPES

    paths: list[Path] = []
    for raw in raw_paths:
        path = Path(raw)
        if path.is_dir():
            paths.extend(
                sorted(p for p in path.iterdir() if p.is_file() and p.suffix.lower() in MEDIA_TYPES)
            )
        else:
            paths.append(path)
    return paths


def _tenant(value: str) -> str:
    from groundedai.security.keys import TENANT_RE

    if not TENANT_RE.match(value):
        raise argparse.ArgumentTypeError(
            "a tenant name has 1-40 lower-case letters, digits, '-' or '_'"
        )
    return value


def _tenant_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--tenant",
        type=_tenant,
        default="default",
        help="the tenant whose documents are used (default: the operator's tenant, 'default')",
    )


def cmd_ingest(args: argparse.Namespace) -> int:
    services = _services(get_settings())
    failures = 0
    try:
        for path in expand_paths(args.paths):
            try:
                row = services.ingestion.ingest_bytes(
                    path.name, None, path.read_bytes(), tenant=args.tenant
                )
            except GroundedAIError as exc:
                print(f"{path.name}: rejected ({exc.code}) {exc.message}")
                failures += 1
                continue
            except OSError as exc:
                print(f"{path.name}: cannot read file ({exc.strerror})")
                failures += 1
                continue
            if row.status == "ready":
                print(f"{path.name}: ready as {row.id} ({row.chunk_count} chunks)")
            else:
                print(f"{path.name}: {row.status} ({row.error_code}) {row.error_message}")
                failures += 1
    finally:
        services.close()
    return 1 if failures else 0


def cmd_reindex(args: argparse.Namespace) -> int:
    """Re-index the ready documents that were indexed with older settings."""
    from groundedai.services.ingestion_service import ReindexOutcome

    services = _services(get_settings())
    try:
        summary = services.reindex.summary()
        print(
            f"{summary.outdated} of {summary.ready} ready document(s) were indexed with older "
            "settings."
        )
        for item in summary.differences:
            print(f"  {item.setting}: {item.indexed} -> {item.current} ({item.documents})")
        if summary.outdated_without_source:
            print(
                f"{summary.outdated_without_source} of them cannot be re-indexed: the original "
                "file is not stored (upload it again)."
            )
        if args.dry_run or not summary.reindexable:
            return 0
        job, _ = services.reindex.start()
        if job is None:
            return 0
        print(f"Re-indexing {job.total} document(s); each keeps its index if this fails.")

        def report(position: int, outcome: ReindexOutcome) -> None:
            if outcome.result == "reindexed":
                line = f"re-indexed ({outcome.chunks_before} -> {outcome.chunks_after} chunks)"
            elif outcome.result == "current":
                line = "already current"
            elif outcome.result == "skipped":
                line = f"skipped: {outcome.detail}"
            else:
                line = f"failed ({outcome.code}): {outcome.detail}"
            print(f"  [{position}/{job.total}] {outcome.title}: {line}", flush=True)

        services.reindex.run(job, report)
        print(f"{job.reindexed} re-indexed, {len(job.failed)} failed, {len(job.skipped)} skipped.")
        return 1 if job.failed else 0
    finally:
        services.close()


def cmd_ask(args: argparse.Namespace) -> int:
    from groundedai.schemas.query import QueryRequest

    services = _services(get_settings())
    try:
        response = services.qa.answer(
            QueryRequest(
                question=args.question,
                top_k=args.top_k,
                retrieval_mode=args.mode,
                include_diagnostics=args.json,
            ),
            tenant=args.tenant,
        )
    finally:
        services.close()
    if args.json:
        _print_json(response.model_dump())
        return 0
    mode = "LLM" if response.provider.is_llm else "DEMO (extractive, not an LLM)"
    print(f"[{response.status}] provider={response.provider.name} ({mode})")
    print(response.answer or response.abstention_reason or "")
    for source in response.sources:
        if source.cited:
            pages = f" p.{source.page_start}" if source.page_start else ""
            print(f"  [{source.label}] {source.document_title}{pages}: {source.excerpt}")
    for warning in response.warnings:
        print(f"  warning: {warning}")
    return 0


def cmd_retrieve(args: argparse.Namespace) -> int:
    from groundedai.schemas.query import RetrieveRequest

    services = _services(get_settings())
    try:
        response = services.qa.retrieve(
            RetrieveRequest(query=args.query, top_k=args.top_k, retrieval_mode=args.mode),
            tenant=args.tenant,
        )
    finally:
        services.close()
    if args.json:
        _print_json(response.model_dump())
        return 0
    for item in response.results:
        scores = item.scores
        print(
            f"{item.rank}. {item.document_title} [{item.chunk_id}] fused={scores.fused} "
            f"lexical_rank={scores.lexical_rank} dense_rank={scores.dense_rank} "
            f"terms={','.join(item.matched_terms)}"
        )
    print(f"timings: {response.diagnostics.timings_ms}")
    return 0


def cmd_eval_retrieval(args: argparse.Namespace) -> int:
    from groundedai.evaluation.dataset import load_dataset
    from groundedai.evaluation.reporting import render_markdown, write_report
    from groundedai.evaluation.retrieval_benchmark import BenchmarkConfig, run_retrieval_benchmark

    settings = get_settings()
    dataset = load_dataset(Path(args.dataset_dir) if args.dataset_dir else settings.dataset_dir)
    config = BenchmarkConfig.from_file(Path(args.config))
    with tempfile.TemporaryDirectory(prefix="groundedai-bench-", ignore_cleanup_errors=True) as tmp:
        report = run_retrieval_benchmark(
            dataset, config, workdir=Path(tmp), progress=lambda message: print(message, flush=True)
        )
    paths = write_report(report, Path(args.out))
    print(render_markdown(report))
    print("Written:", ", ".join(str(path) for path in paths.values()))
    return 0


def cmd_eval_generation(args: argparse.Namespace) -> int:
    from groundedai.evaluation.dataset import load_dataset
    from groundedai.evaluation.generation_eval import INDEX_AND_MODEL_SETTINGS, run_generation_eval
    from groundedai.evaluation.index import build_index
    from groundedai.evaluation.reporting import render_markdown, write_report
    from groundedai.generation.providers import build_generation_provider
    from groundedai.ingestion.chunking import ChunkingConfig
    from groundedai.retrieval.embeddings import build_embedding_provider
    from groundedai.retrieval.rerank import shared_cross_encoder

    recorded = None
    base = get_settings()
    if args.settings_from:
        try:
            recorded = _load_recorded_settings(Path(args.settings_from))
            # The recorded values replace GROUNDEDAI_* variables, .env and defaults for every
            # setting that can change results; options given on the command line still apply.
            base = Settings(_env_file=None, **{**base.model_dump(), **recorded[0]})
        except (OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    overrides: dict[str, Any] = {"generation_provider": args.provider}
    if args.prompt_version:
        overrides["prompt_version"] = args.prompt_version
    if args.model:
        key = "ollama_model" if args.provider == "ollama" else "hf_generation_model"
        overrides[key] = args.model
    settings = base.model_copy(update=overrides)
    dataset = load_dataset(Path(args.dataset_dir) if args.dataset_dir else settings.dataset_dir)
    if recorded is not None:
        for note in _differences_from_recording(args, settings, dataset.fingerprint, recorded):
            print(f"Differs from the recorded run: {note}", flush=True)
    embedding = build_embedding_provider(settings)
    provider = build_generation_provider(settings)
    reranker = shared_cross_encoder(settings, settings.reranker_model) if args.rerank else None
    with tempfile.TemporaryDirectory(prefix="groundedai-gen-", ignore_cleanup_errors=True) as tmp:
        corpus = build_index(
            dataset,
            embedding,
            ChunkingConfig.from_settings(settings),
            Path(tmp),
            "generation",
            progress=lambda message: print(message, flush=True),
        )
        try:
            report = run_generation_eval(
                dataset,
                corpus,
                provider,
                retrieval_mode=args.mode,
                fusion=settings.fusion,
                top_k=args.top_k,
                reranker=reranker,
                max_context_chars=settings.max_context_chars,
                timeout_s=args.timeout,
                limit=args.limit,
                progress=lambda message: print(message, flush=True),
                checkpoint=Path(args.checkpoint) if args.checkpoint else None,
                prompt_version=settings.prompt_version,
                conflict_check=settings.conflict_check,
                pipeline_settings=recorded[1] if recorded is not None else None,
                run_config={
                    "chunk_size": settings.chunk_size,
                    "chunk_overlap": settings.chunk_overlap,
                    "embedding_query_prefix": settings.embedding_query_prefix,
                    "max_new_tokens": settings.max_new_tokens,
                    "temperature": settings.temperature,
                    "limit": args.limit,
                    # Effective values of every setting read here (see INDEX_AND_MODEL_SETTINGS).
                    "settings": {
                        name: getattr(settings, name) for name in INDEX_AND_MODEL_SETTINGS
                    },
                },
            )
        finally:
            corpus.close()
    paths = write_report(report, Path(args.out))
    print(render_markdown(report))
    print("Written:", ", ".join(str(path) for path in paths.values()))
    return 0


RecordedSettings = tuple[dict[str, Any], dict[str, Any], dict[str, Any]]
PIPELINE_SETTINGS_BEFORE_THEY_EXISTED: dict[str, Any] = {
    "claim_detail_check": "off",
    "focus_query": False,
    "search_each_part": False,
    "collapse_copies": False,
    "rerank_with_title": False,
    "complete_passages": False,
}
SETTINGS_BEFORE_THEY_EXISTED: dict[str, Any] = {
    "text_cleanup": "v1",
    "extractive_matching": "exact",
    "extractive_relevance": "v1",
    "pdf_engine": "pypdf",
    "chunk_boundaries": "line",
    "model_runtime": "sentence-transformers",
    "answer_scorer_model": "cross-encoder/ms-marco-MiniLM-L-6-v2",
    "answer_min_score": 0.5,
    # Before 2026-12-14 lists were cut at 700 characters (items carried after an introduction
    # at 500).
    "answer_list_max_chars": 700,
}


def _load_recorded_settings(path: Path) -> RecordedSettings:
    """Settings an earlier answer evaluation recorded: (index and model, pipeline, run_config)."""
    from groundedai.evaluation.generation_eval import INDEX_AND_MODEL_SETTINGS, PIPELINE_SETTINGS

    report = json.loads(path.read_text(encoding="utf-8"))
    config = report.get("run_config") if isinstance(report, dict) else None
    settings = config.get("settings") if isinstance(config, dict) else None
    pipeline = config.get("pipeline_settings") if isinstance(config, dict) else None
    if (
        not isinstance(config, dict)
        or not isinstance(settings, dict)
        or not isinstance(pipeline, dict)
    ):
        raise ValueError(
            f"{path} does not record its settings (answer reports written before 2026-10-14 do "
            "not); set them as described in docs/EVALUATION.md, 'Reproducing'."
        )
    # Settings added after reports were first recorded: a report without them was made with
    # the only behaviour that existed then.
    settings = {**SETTINGS_BEFORE_THEY_EXISTED, **settings}
    pipeline = {**PIPELINE_SETTINGS_BEFORE_THEY_EXISTED, **pipeline}
    missing = sorted(
        (set(INDEX_AND_MODEL_SETTINGS) - set(settings)) | (set(PIPELINE_SETTINGS) - set(pipeline))
    )
    if missing:
        raise ValueError(f"{path} does not record these settings: {', '.join(missing)}")
    return (
        {name: settings[name] for name in INDEX_AND_MODEL_SETTINGS},
        {name: pipeline[name] for name in PIPELINE_SETTINGS},
        config,
    )


def _differences_from_recording(
    args: argparse.Namespace, settings: Settings, fingerprint: str, recorded: RecordedSettings
) -> list[str]:
    """What a run started with --settings-from does differently from the recorded run."""
    recorded_settings, _pipeline, config = recorded
    notes = [
        f"{name} {getattr(settings, name)!r} (recorded {value!r})"
        for name, value in recorded_settings.items()
        if getattr(settings, name) != value
    ]
    given = {
        "retrieval_mode": args.mode,
        "top_k": args.top_k,
        "timeout_s": args.timeout,
        "limit": args.limit,
        "dataset_fingerprint": fingerprint,
    }
    notes += [
        f"{key} {value!r} (recorded {config.get(key)!r})"
        for key, value in given.items()
        if config.get(key) != value
    ]
    if bool(args.rerank) != (config.get("reranker") is not None):
        notes.append(
            f"reranker {'on' if args.rerank else 'off'} (recorded {config.get('reranker')!r})"
        )
    return notes


def cmd_models(args: argparse.Namespace) -> int:
    from groundedai.models.download import DownloadError, download_models
    from groundedai.models.registry import MODELS, missing_files

    settings = get_settings()
    directory = settings.resolved_models_dir
    if args.models_command == "status":
        for spec in MODELS.values():
            state = "missing" if missing_files(directory, spec) else "ready"
            print(f"{spec.name:45} {spec.kind:14} {state}")
        print(f"models directory: {directory}")
        print(f"quality in use: {settings.quality_in_use} (GROUNDEDAI_QUALITY={settings.quality})")
        return 0
    names = args.names or list(MODELS)
    unknown = [name for name in names if name not in MODELS]
    if unknown:
        print(f"unknown model(s): {', '.join(unknown)}; known: {', '.join(MODELS)}")
        return 2
    try:
        download_models([MODELS[name] for name in names], directory)
    except DownloadError as exc:
        print(f"download failed: {exc}")
        return 1
    return 0


def cmd_status(_args: argparse.Namespace) -> int:
    services = _services(get_settings())
    try:
        _print_json(
            {
                "readiness": services.status.readiness().model_dump(),
                "system": services.status.system_status().model_dump(),
            }
        )
    finally:
        services.close()
    return 0


# ------------------------------------------------------------------------ parser
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="groundedai", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="run the API server")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true")
    serve.set_defaults(func=cmd_serve)

    sub.add_parser("migrate", help="apply database migrations").set_defaults(func=cmd_migrate)
    sub.add_parser("status", help="readiness and provider status").set_defaults(func=cmd_status)

    models = sub.add_parser("models", help="download or check the local ONNX models")
    models_sub = models.add_subparsers(dest="models_command", required=True)
    download = models_sub.add_parser("download", help="fetch the pinned model files once")
    download.add_argument("names", nargs="*", help="model names (default: all)")
    models_sub.add_parser("status", help="which models are downloaded")
    models.set_defaults(func=cmd_models)

    ingest = sub.add_parser("ingest", help="ingest files or directories synchronously")
    ingest.add_argument("paths", nargs="+")
    _tenant_argument(ingest)
    ingest.set_defaults(func=cmd_ingest)

    reindex = sub.add_parser(
        "reindex", help="re-index documents indexed with older settings (text clean-up, ...)"
    )
    reindex.add_argument("--dry-run", action="store_true", help="only list what differs")
    reindex.set_defaults(func=cmd_reindex)

    ask = sub.add_parser("ask", help="answer a question")
    ask.add_argument("question")
    ask.add_argument("--top-k", type=int, default=None)
    ask.add_argument("--mode", choices=["lexical", "dense", "hybrid"], default=None)
    ask.add_argument("--json", action="store_true")
    _tenant_argument(ask)
    ask.set_defaults(func=cmd_ask)

    retrieve = sub.add_parser("retrieve", help="inspect retrieval for a query")
    retrieve.add_argument("query")
    retrieve.add_argument("--top-k", type=int, default=None)
    retrieve.add_argument("--mode", choices=["lexical", "dense", "hybrid"], default=None)
    retrieve.add_argument("--json", action="store_true")
    _tenant_argument(retrieve)
    retrieve.set_defaults(func=cmd_retrieve)

    evaluate = sub.add_parser("eval", help="offline evaluation")
    eval_sub = evaluate.add_subparsers(dest="eval_command", required=True)

    retrieval = eval_sub.add_parser("retrieval", help="compare retrieval configurations")
    retrieval.add_argument("--config", default="evaluation/configs/retrieval_offline.json")
    retrieval.add_argument("--dataset-dir", default=None)
    retrieval.add_argument("--out", default="evaluation/reports/local")
    retrieval.set_defaults(func=cmd_eval_retrieval)

    generation = eval_sub.add_parser("generation", help="end-to-end answer evaluation")
    generation.add_argument(
        "--provider",
        choices=["extractive-demo", "ollama", "huggingface-local"],
        default="extractive-demo",
    )
    generation.add_argument("--model", default=None, help="override the provider's model")
    generation.add_argument("--mode", choices=["lexical", "dense", "hybrid"], default="hybrid")
    generation.add_argument("--top-k", type=int, default=5)
    generation.add_argument("--rerank", action="store_true")
    generation.add_argument("--limit", type=int, default=None)
    generation.add_argument(
        "--prompt-version",
        choices=["answer-v1", "answer-v2"],
        default=None,
        help="answer prompt (default: GROUNDEDAI_PROMPT_VERSION or answer-v2)",
    )
    generation.add_argument("--timeout", type=float, default=300.0)
    generation.add_argument("--dataset-dir", default=None)
    generation.add_argument("--out", default="evaluation/reports/local")
    generation.add_argument(
        "--checkpoint",
        default=None,
        help="JSONL file: save each scored question as it finishes and resume from it",
    )
    generation.add_argument(
        "--settings-from",
        default=None,
        metavar="REPORT.json",
        help=(
            "use every setting recorded in an earlier answer report instead of GROUNDEDAI_* "
            "variables, .env and defaults (options given here still apply)"
        ),
    )
    generation.set_defaults(func=cmd_eval_generation)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except GroundedAIError as exc:
        print(f"error ({exc.code}): {exc.message}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
