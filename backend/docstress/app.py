"""Local web app: the report explorer plus an API to run suites, replay and shrink cases.

    docstress ui            # http://127.0.0.1:8770

Runs on this machine only (binds to 127.0.0.1). A run executes in a background thread; the page
polls its progress. Runs are kept in memory and lost when the server stops: download the report
or a case to keep it.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from docstress import __version__
from docstress.case import replay
from docstress.catalog import UI_TARGETS, info
from docstress.edits import FAMILIES, Family, generate_variants
from docstress.model import builtin_suite
from docstress.report import build_report
from docstress.runner import TargetSpec, run_suite
from docstress.targets import TARGETS


class RunRequest(BaseModel):
    suite: str = "arden_hx200"
    targets: list[str] = Field(min_length=1, max_length=8)
    families: list[str] | None = None
    facts: list[str] | None = None


@dataclass(slots=True)
class _Run:
    id: str
    request: RunRequest
    total: int
    done: int = 0
    status: str = "running"  # running | finished | failed
    error: str | None = None
    report: dict[str, Any] | None = None
    log: list[str] = field(default_factory=list)


def _execute(run: _Run) -> None:
    try:
        suite = builtin_suite(run.request.suite)
        families = tuple(run.request.families or FAMILIES)
        variants = generate_variants(suite, families=families)  # type: ignore[arg-type]
        if run.request.facts:
            variants = [v for v in variants if v.fact in set(run.request.facts)]

        def progress(message: str) -> None:
            run.done += 1
            run.log.append(message)

        result = run_suite(
            suite,
            [TargetSpec(name) for name in run.request.targets],
            variants,
            progress,
            facts=run.request.facts or None,
        )
        run.report = build_report(result)
        run.status = "finished"
    except Exception as error:  # reported to the page
        run.status = "failed"
        run.error = f"{type(error).__name__}: {error}"


def create_app(static_dir: Path | None = None) -> FastAPI:
    app = FastAPI(title="DocStress", version=__version__, docs_url="/api/docs")
    runs: dict[str, _Run] = {}
    lock = threading.Lock()

    @app.get("/api/info")
    def get_info() -> dict[str, Any]:
        return info()

    @app.post("/api/runs", status_code=202)
    def start(request: RunRequest) -> dict[str, Any]:
        unknown = [t for t in request.targets if t not in UI_TARGETS or t not in TARGETS]
        if unknown:
            raise HTTPException(422, f"Unknown targets: {unknown}")
        bad = [f for f in request.families or [] if f not in FAMILIES]
        if bad:
            raise HTTPException(422, f"Unknown edit families: {bad}")
        try:
            suite = builtin_suite(request.suite)
        except FileNotFoundError as error:
            raise HTTPException(404, f"Unknown suite {request.suite!r}") from error
        families: tuple[Family, ...] = tuple(request.families or FAMILIES)  # type: ignore[arg-type]
        variants = generate_variants(suite, families=families)
        if request.facts:
            variants = [v for v in variants if v.fact in set(request.facts)]
        run = _Run(uuid.uuid4().hex[:12], request, total=len(variants) + 1)
        with lock:
            if any(r.status == "running" for r in runs.values()):
                raise HTTPException(409, "A run is already in progress")
            runs[run.id] = run
        threading.Thread(target=_execute, args=(run,), daemon=True).start()
        return {"id": run.id, "total": run.total}

    @app.get("/api/runs/{run_id}")
    def status(run_id: str) -> dict[str, Any]:
        run = runs.get(run_id)
        if run is None:
            raise HTTPException(404, "Unknown run")
        return {
            "id": run.id,
            "status": run.status,
            "done": run.done,
            "total": run.total,
            "error": run.error,
            "last": run.log[-1] if run.log else None,
        }

    @app.get("/api/runs/{run_id}/report")
    def report(run_id: str) -> dict[str, Any]:
        run = runs.get(run_id)
        if run is None or run.report is None:
            raise HTTPException(404, "No report for this run")
        return run.report

    @app.post("/api/replay")
    def replay_case(case: dict[str, Any]) -> dict[str, Any]:
        try:
            result = replay(case)
        except (KeyError, ValueError) as error:
            raise HTTPException(422, f"Not a valid case: {error}") from error
        return {
            "reproduced": result.reproduced,
            "documents_identical": result.documents_identical,
            "differences": result.differences,
            "diagnosis": result.diagnosis,
        }

    @app.post("/api/shrink")
    def shrink_case(case: dict[str, Any]) -> dict[str, Any]:
        from docstress.shrink import shrink

        try:
            result = shrink(case)
        except (KeyError, ValueError, RuntimeError) as error:
            raise HTTPException(422, str(error)) from error
        return {
            "case": result.case,
            "blocks": [result.blocks_before, result.blocks_after],
            "documents": [result.documents_before, result.documents_after],
        }

    if static_dir is not None and (static_dir / "docstress.html").exists():
        app.mount("/assets", StaticFiles(directory=static_dir / "assets"), name="assets")

        @app.get("/", include_in_schema=False)
        def index() -> FileResponse:
            return FileResponse(static_dir / "docstress.html")

        @app.get("/{name}", include_in_schema=False)
        def static_file(name: str) -> FileResponse:
            path = (static_dir / name).resolve()
            if path.parent != static_dir.resolve() or not path.is_file():
                raise HTTPException(404, "Not found")
            return FileResponse(path)

    return app
