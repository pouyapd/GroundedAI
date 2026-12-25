"""Local web app: the report explorer plus an API to run suites, replay and shrink cases.

    docstress ui            # http://127.0.0.1:8770

Runs on this machine only (binds to 127.0.0.1). A run executes in a background thread; the page
polls its progress and can stop it. Runs are kept in memory and lost when the server stops:
download the report or a case to keep it.
"""

from __future__ import annotations

import socket
import threading
import urllib.error
import urllib.parse
import urllib.request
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
from docstress.catalog import info
from docstress.execution import Plan, Progress, RunCancelled, execute, plan_run
from docstress.guard import LocalOnlyMiddleware
from docstress.targets.http import check_url


class RunRequest(BaseModel):
    suite: str = "arden_hx200"
    targets: list[str] = Field(min_length=1, max_length=9)
    families: list[str] | None = None
    facts: list[str] | None = None
    # Only for the "http" target: the base URL of the system under test.
    http_url: str | None = Field(default=None, max_length=500)


class HttpCheck(BaseModel):
    url: str = Field(max_length=500)


@dataclass(slots=True)
class _Run:
    id: str
    request: RunRequest
    plan: Plan
    progress: Progress
    status: str = "running"  # running | finished | failed | cancelled
    error: str | None = None
    report: dict[str, Any] | None = None
    cancel: threading.Event = field(default_factory=threading.Event)


def _execute(run: _Run) -> None:
    def on_progress(state: Progress) -> None:
        run.progress = state

    try:
        run.report = execute(run.plan, on_progress, run.cancel.is_set)
        run.status = "finished"
    except RunCancelled:
        run.status = "cancelled"
    except Exception as error:  # reported to the page
        run.status = "failed"
        run.error = f"{type(error).__name__}: {error}"


def check_http_url(url: str) -> str:
    """The URL a user typed for the HTTP target, or ValueError with a message for them."""
    return check_url(url)


def _confirmed_case(case: dict[str, Any], allow_url: str | None) -> None:
    """Refuse to replay an HTTP case unless the request names the URL it will contact.

    A case or report file can come from someone else. Replaying an HTTP case resets that system
    and uploads documents to it, so the interface shows the URL and asks first, and sends it
    back here as ``allow_url``.
    """
    spec = case.get("target", {}).get("spec", {})
    if spec.get("name") != "http":
        return
    url = check_url(str(spec.get("options", {}).get("url", "")))
    if allow_url is None or check_url(allow_url) != url:
        raise HTTPException(
            403,
            f"This case replays against {url}: it calls /reset there and uploads documents. "
            "Confirm that this is your own test instance to replay it.",
        )


def probe_http_target(url: str, timeout: float = 5.0) -> dict[str, Any]:
    """Non-destructive check of an HTTP target: GET /extracted (never /reset or /documents)."""
    base = check_http_url(url)
    # check_http_url allows only http and https.
    request = urllib.request.Request(  # noqa: S310
        f"{base}/extracted", headers={"Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            return {
                "reachable": True,
                "status": response.status,
                "extracted": True,
                "detail": "The system answered and exposes extracted page text.",
            }
    except urllib.error.HTTPError as error:
        exposed = error.code != 404
        return {
            "reachable": True,
            "status": error.code,
            "extracted": False,
            "detail": (
                "The system answered; it does not expose extracted text (extraction will be "
                "reported as not exposed)."
                if not exposed
                else f"The system answered with HTTP {error.code} on /extracted."
            ),
        }
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        return {
            "reachable": False,
            "status": None,
            "extracted": False,
            "detail": _connection_problem(getattr(error, "reason", error), timeout),
        }


def _connection_problem(reason: object, timeout: float) -> str:
    """A plain explanation of why a connection failed, with what to check."""
    if isinstance(reason, ConnectionRefusedError):
        return (
            "Connection refused: nothing answers at this address. "
            "Is the system running, and is the port right?"
        )
    if isinstance(reason, (TimeoutError, socket.timeout)):
        return (
            f"No answer within {timeout:g} s. "
            "Is the system running and reachable from this computer?"
        )
    if isinstance(reason, socket.gaierror):
        return "The host name could not be resolved. Check the spelling of the URL."
    return f"Could not connect: {reason}"


def create_app(static_dir: Path | None = None) -> FastAPI:
    app = FastAPI(title="DocStress", version=__version__, docs_url="/api/docs")
    app.add_middleware(LocalOnlyMiddleware)
    runs: dict[str, _Run] = {}
    lock = threading.Lock()

    @app.get("/api/info")
    def get_info() -> dict[str, Any]:
        return info()

    @app.post("/api/runs", status_code=202)
    def start(request: RunRequest) -> dict[str, Any]:
        try:
            url = check_http_url(request.http_url or "") if "http" in request.targets else None
            plan = plan_run(request.suite, request.targets, request.families, request.facts, url)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        run = _Run(uuid.uuid4().hex[:12], request, plan, Progress(plan.total))
        with lock:
            if any(r.status == "running" for r in runs.values()):
                raise HTTPException(409, "A run is already in progress")
            runs[run.id] = run
        threading.Thread(target=_execute, args=(run,), daemon=True).start()
        return {"id": run.id, "total": plan.total}

    @app.get("/api/runs/{run_id}")
    def status(run_id: str) -> dict[str, Any]:
        run = runs.get(run_id)
        if run is None:
            raise HTTPException(404, "Unknown run")
        return {"id": run.id, "status": run.status, "error": run.error, **run.progress.to_dict()}

    @app.post("/api/runs/{run_id}/cancel")
    def cancel(run_id: str) -> dict[str, Any]:
        run = runs.get(run_id)
        if run is None:
            raise HTTPException(404, "Unknown run")
        run.cancel.set()
        return {"id": run.id, "status": run.status}

    @app.post("/api/targets/http/check")
    def check_http(body: HttpCheck) -> dict[str, Any]:
        try:
            return probe_http_target(body.url)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.get("/api/runs/{run_id}/report")
    def report(run_id: str) -> dict[str, Any]:
        run = runs.get(run_id)
        if run is None or run.report is None:
            raise HTTPException(404, "No report for this run")
        return run.report

    @app.post("/api/replay")
    def replay_case(case: dict[str, Any], allow_url: str | None = None) -> dict[str, Any]:
        try:
            _confirmed_case(case, allow_url)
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
    def shrink_case(case: dict[str, Any], allow_url: str | None = None) -> dict[str, Any]:
        from docstress.shrink import shrink

        try:
            _confirmed_case(case, allow_url)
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
        samples = static_dir / "docstress-samples"
        if samples.is_dir():
            # One precomputed sample run per suite, fetched when the suite is first shown.
            app.mount("/docstress-samples", StaticFiles(directory=samples), name="samples")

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
