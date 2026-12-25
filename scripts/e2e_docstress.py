"""Browser end-to-end check of the DocStress app, in a real Chromium.

    python scripts/e2e_docstress.py                    # the in-browser demo build
    python scripts/e2e_docstress.py --local            # the local app (docstress ui)
    python scripts/e2e_docstress.py --url https://example.org/docstress/
    python scripts/e2e_docstress.py --screenshots docs/docstress/screenshots

Without ``--url`` or ``--local`` it serves ``frontend/dist-docstress-browser`` under
``/GroundedAI/docstress/``, as GitHub Pages would. Build it first::

    python scripts/build_browser_runtime.py build
    python scripts/build_docstress_sample.py
    cd frontend && npm run build:docstress-browser

``--local`` starts ``docstress ui`` on a free port with ``frontend/dist-docstress``
(``npm run build:docstress``), so the same journey runs against the local server.

The journey: loading and every page; the suite catalogue; the AI system URL form (a URL
with credentials is refused before any request); a complete run on a generated suite;
stopping a run; switching runs; reload restore; failure filters, search and the matrix;
replay and shrink of a failure; report export (JSON, CSV, print) and import (valid,
duplicate, invalid); analytics measures, target filter, heatmap tooltips and links;
both themes; the phone layout of every page; in the browser demo, a run without the Pyodide
CDN (a clear error, then "Try again" once it is back). It also records every network request: the
page may load its own files and, for the in-browser runtime, the Pyodide files from
cdn.jsdelivr.net; nothing else, and nothing is sent with a method other than GET.

Needs ``playwright`` with Chromium (not a project dependency:
``pip install playwright && playwright install chromium``). Exit status 0 means every
check passed.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import functools
import http.server
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
BROWSER_DIST = FRONTEND / "dist-docstress-browser"
LOCAL_DIST = FRONTEND / "dist-docstress"
PAGES_PREFIX = "/GroundedAI/docstress/"
CDN_HOST = "cdn.jsdelivr.net"
RUN_SUITE = "kestrel_sla"
DEFAULT_SUITE = "arden_hx200"
SUITE_COUNT = 6
PAGES = {
    "overview": "Overview",
    "suites": "Test Suites",
    "systems": "AI Systems",
    "runs": "Test Runs",
    "failures": "Failure Explorer",
    "analytics": "Analytics",
    "reports": "Reports",
    "settings": "Settings",
}
# The first run in the browser downloads and starts Pyodide.
RUN_TIMEOUT_MS = 420_000
STEP_TIMEOUT_MS = 30_000
DESKTOP = {"width": 1440, "height": 900}
PHONE = {"width": 390, "height": 844}


class Checks:
    def __init__(self) -> None:
        self.results: list[tuple[str, bool, str]] = []

    def check(self, name: str, condition: bool, detail: str = "") -> bool:
        self.results.append((name, condition, detail))
        print(
            f"{'PASS' if condition else 'FAIL'}  {name}{f'  ({detail})' if detail else ''}",
            flush=True,
        )
        return condition

    @property
    def failed(self) -> int:
        return sum(1 for _, ok, _ in self.results if not ok)


# --------------------------------------------------------------------------- servers


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass


def _serve_static(dist: Path) -> tuple[http.server.ThreadingHTTPServer, str, Path]:
    """The build as GitHub Pages would serve it: under a sub-path, with an index.html."""
    site = Path(tempfile.mkdtemp(prefix="docstress-site-"))
    target = site / PAGES_PREFIX.strip("/")
    shutil.copytree(dist, target)
    shutil.copyfile(target / "docstress.html", target / "index.html")
    handler = functools.partial(_QuietHandler, directory=str(site))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}{PAGES_PREFIX}", site


class _TargetHandler(http.server.BaseHTTPRequestHandler):
    """A stand-in for the user's own test instance: answers the connection check only."""

    seen: list[str] = []  # noqa: RUF012 - shared by every request of this small server

    def do_GET(self) -> None:
        _TargetHandler.seen.append(self.path)
        body = json.dumps({"documents": []}).encode()
        self.send_response(200 if self.path == "/extracted" else 404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        pass


def _serve_target() -> tuple[http.server.ThreadingHTTPServer, str]:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _TargetHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@contextlib.contextmanager
def _local_app() -> Iterator[str]:
    """``docstress ui`` on a free port, stopped afterwards."""
    port = _free_port()
    beside = Path(sys.executable).with_name("docstress.exe" if os.name == "nt" else "docstress")
    found = str(beside) if beside.exists() else shutil.which("docstress")
    if found is None:
        raise RuntimeError("docstress is not installed: pip install -e backend")
    command = [found]
    process = subprocess.Popen(  # noqa: S603 - our own command, no shell
        [*command, "ui", "--port", str(port), "--static", str(LOCAL_DIST)],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    url = f"http://127.0.0.1:{port}/"
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            with (
                contextlib.suppress(OSError),
                urllib.request.urlopen(f"{url}api/info", timeout=2),  # noqa: S310 - local
            ):
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("docstress ui did not start")
        yield url
    finally:
        process.terminate()
        process.wait(timeout=20)


# --------------------------------------------------------------------------- helpers


def _go(page: Any, base: str, route: str) -> None:
    page.goto(f"{base}#/{route}")
    page.wait_for_selector("main h1", timeout=STEP_TIMEOUT_MS)


def _wait_select(page: Any, predicate: str) -> None:
    """Wait until some select on the page satisfies a JavaScript predicate."""
    page.wait_for_function(
        f"() => [...document.querySelectorAll('select')].some({predicate})", timeout=STEP_TIMEOUT_MS
    )


def _h1(page: Any) -> str:
    return str(page.locator("main h1").first.inner_text()).strip()


def _main(page: Any) -> str:
    return str(page.inner_text("main"))


def _suite_select(page: Any) -> Any:
    return page.get_by_role("combobox", name=re.compile(r"^Suite( shown)?$")).first


def _run_select(page: Any) -> Any:
    return page.get_by_role("combobox", name=re.compile(r"^Run( shown)?$")).first


def _options(select: Any) -> list[str]:
    return list(select.evaluate("s => [...s.options].map(o => o.value)"))


def _labelled_select(page: Any, label: str) -> Any:
    return page.locator(f"main label.ds-select:has(> span:text-is('{label}')) select")


def _wait_for_run(page: Any, timeout: int = RUN_TIMEOUT_MS) -> str:
    """Wait for the run on the Test Runs page to end; return the Execution card status."""
    stop = page.get_by_role("button", name="Stop")
    stop.wait_for(state="visible", timeout=STEP_TIMEOUT_MS)
    stop.wait_for(state="hidden", timeout=timeout)
    card = (
        page.locator("section, div").filter(has=page.get_by_role("heading", name="Execution")).last
    )
    for status in ("Finished", "Stopped", "Failed"):
        if card.get_by_text(status, exact=True).count():
            return status
    return "unknown"


def _shot(page: Any, shots: Path | None, name: str, full: bool = False) -> None:
    if shots is None:
        return
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(300)
    if not full:
        _dismiss_notifications(page)
        page.screenshot(path=str(shots / f"{name}.png"))
        return
    # A whole page: make the window as tall as the page, so the side bar (one screen high)
    # reaches the bottom of the picture as it does on screen.
    size = page.viewport_size
    height = page.evaluate("document.documentElement.scrollHeight")
    page.set_viewport_size({"width": size["width"], "height": max(height, size["height"])})
    page.wait_for_timeout(300)
    _dismiss_notifications(page)
    page.screenshot(path=str(shots / f"{name}.png"))
    page.set_viewport_size(size)
    page.wait_for_timeout(200)


def _dismiss_notifications(page: Any) -> None:
    """Close notifications of earlier steps; in normal use they close after a few seconds."""
    size = page.viewport_size
    page.mouse.move(size["width"] - 4, size["height"] - 4)  # no hover highlight in the picture
    for _ in range(3):
        buttons = page.locator(".ds-toasts").get_by_role("button", name="Dismiss").all()
        if not buttons:
            return
        for button in buttons:
            with contextlib.suppress(Exception):
                button.click(timeout=1000)
        page.wait_for_timeout(400)


def _download(page: Any, click: Any, work: Path) -> Path:
    with page.expect_download(timeout=STEP_TIMEOUT_MS) as info:
        click()
    download = info.value
    path = work / download.suggested_filename
    download.save_as(str(path))
    return path


def _no_overflow(page: Any) -> tuple[bool, str]:
    widths = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
    return widths[0] <= widths[1] + 1, f"page {widths[0]} px, window {widths[1]} px"


# --------------------------------------------------------------------------- journey


def journey(
    page: Any, base: str, mode: str, checks: Checks, shots: Path | None, work: Path
) -> None:
    started = time.monotonic()
    _go(page, base, "overview")
    _wait_select(page, "s => [...s.options].some(o => o.value.startsWith('sample-'))")
    checks.check(
        "the app loads with the overview",
        _h1(page) == "Overview",
        f"{time.monotonic() - started:.1f} s",
    )
    with contextlib.suppress(Exception):  # the catalog may arrive after the sample
        _wait_select(page, f"s => s.options.length === {SUITE_COUNT}")
    checks.check(
        "every built-in suite is in the suite list",
        len(_options(_suite_select(page))) == SUITE_COUNT,
    )
    checks.check(
        "the precomputed sample of the default suite is shown",
        _run_select(page).input_value() == f"sample-{DEFAULT_SUITE}",
    )
    checks.check("sample data is labelled as precomputed", "Sample run" in _main(page))
    _shot(page, shots, "overview")

    for route, title in PAGES.items():
        _go(page, base, route)
        checks.check(f"page '{title}' renders", _h1(page) == title)
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Analytics").click()
    page.wait_for_url(re.compile(r"#/analytics"))
    checks.check("the sidebar navigates", _h1(page) == "Analytics")

    # ------------------------------------------------------------ suites
    _go(page, base, "suites")
    run_buttons = page.get_by_role("button", name="Run this suite")
    checks.check("the suite catalogue lists every suite", run_buttons.count() == SUITE_COUNT)
    _shot(page, shots, "suites", full=True)
    card = page.get_by_role("heading", name=re.compile("Kestrel")).locator(
        "xpath=ancestor::*[.//button[normalize-space()='Run this suite']][1]"
    )
    card.get_by_role("button", name="Run this suite").click()
    page.wait_for_url(re.compile(r"#/runs"))
    _wait_select(page, f"s => s.value === 'sample-{RUN_SUITE}'")
    checks.check(
        "'Run this suite' opens Test Runs with that suite and its sample",
        _suite_select(page).input_value() == RUN_SUITE
        and _run_select(page).input_value() == f"sample-{RUN_SUITE}",
    )

    # ------------------------------------------------------------ AI systems: URL handling
    _go(page, base, "systems")
    _shot(page, shots, "systems", full=True)
    target, target_url = _serve_target()
    try:
        field = page.get_by_label("Base URL of your test instance")
        button = page.get_by_role("button", name="Check connection")
        secret_url = target_url.replace("http://", "http://user:pass@")
        _TargetHandler.seen.clear()
        field.fill(secret_url)
        button.click()
        alert = page.get_by_role("alert")
        alert.wait_for(timeout=STEP_TIMEOUT_MS)
        checks.check("a URL with credentials is refused", "credentials" in alert.inner_text())
        checks.check("a refused URL is never contacted", not _TargetHandler.seen)
        checks.check(
            "a refused URL is not stored",
            "pass@" not in page.evaluate("JSON.stringify({...sessionStorage, ...localStorage})"),
        )
        field.fill("ftp://127.0.0.1/")
        button.click()
        page.wait_for_timeout(200)
        checks.check(
            "a non-HTTP URL is refused", "Only http" in page.get_by_role("alert").inner_text()
        )
        field.fill(target_url)
        button.click()
        status = page.get_by_role("status").filter(has_text=re.compile("HTTP|reach|answer", re.I))
        status.wait_for(timeout=STEP_TIMEOUT_MS)
        checks.check(
            "the connection check reaches the user's own instance with GET /extracted",
            _TargetHandler.seen == ["/extracted"],
            status.inner_text(),
        )
        storage = page.evaluate(
            "({ session: JSON.stringify({...sessionStorage}),"
            " local: JSON.stringify({...localStorage}) })"
        )
        checks.check(
            "the URL is kept in session storage only",
            target_url in storage["session"] and target_url not in storage["local"],
        )
        if mode == "browser":
            checks.check(
                "the browser demo says HTTP runs need the local app",
                "Runs need the local app" in _main(page),
            )
        page.get_by_role("button", name="Forget URL").click()
        checks.check(
            "'Forget URL' removes it",
            target_url not in page.evaluate("JSON.stringify({...sessionStorage})"),
        )
    finally:
        target.shutdown()

    # ------------------------------------------------------------ a complete run
    _go(page, base, "runs")
    _suite_select(page).select_option(RUN_SUITE)
    before = set(_options(_run_select(page)))
    page.get_by_role("button", name="Quick preset").click()
    summary = page.get_by_text(re.compile(r"\d+ tests · \d+ edited variants")).first.inner_text()
    expected_tests = int(summary.split(" tests")[0])
    if mode == "browser":
        # First without the Pyodide CDN: the run must fail with an explanation, and "Try
        # again" must work once the network is back (a failed download is not kept).
        blocked = f"**/{CDN_HOST}/**"
        page.route(blocked, lambda route: route.abort())
        page.get_by_role("button", name="Run tests").click()
        callout = page.locator(".ds-callout-bad")
        callout.wait_for(timeout=STEP_TIMEOUT_MS)
        checks.check(
            "without the CDN, the run fails and says why",
            "could not be downloaded from cdn.jsdelivr.net" in callout.inner_text(),
        )
        page.unroute(blocked)
    started = time.monotonic()
    if mode == "browser":
        page.get_by_role("button", name="Try again").click()
    else:
        page.get_by_role("button", name="Run tests").click()
    if shots:
        with contextlib.suppress(Exception):
            # Part-way through, so the progress bar and the counts show.
            page.get_by_text(re.compile(r"\b([4-9]|1\d) of \d+ variants")).first.wait_for(
                timeout=RUN_TIMEOUT_MS
            )
            _shot(page, shots, "execution")
    status = _wait_for_run(page)
    seconds = time.monotonic() - started
    checks.check("a quick run completes", status == "Finished", f"{seconds:.0f} s, {summary}")
    after = _options(_run_select(page))
    new_runs = [r for r in after if r not in before]
    checks.check(
        "the finished run is added and shown",
        len(new_runs) == 1 and _run_select(page).input_value() == new_runs[0],
    )
    run_id = new_runs[0] if new_runs else ""
    checks.check("the run's tests match the preset", f"{expected_tests}" in _main(page))

    # ------------------------------------------------------------ stopping a run
    page.get_by_role("button", name="Full suite").click()
    page.get_by_role("button", name="Run tests").click()
    page.get_by_role("button", name="Stop").wait_for(timeout=STEP_TIMEOUT_MS)
    page.wait_for_timeout(1500)
    page.get_by_role("button", name="Stop").click()
    page.get_by_role("button", name="Stop").wait_for(state="hidden", timeout=STEP_TIMEOUT_MS)
    checks.check("a run can be stopped", "Stopped" in _main(page))
    checks.check("a stopped run saves no report", _options(_run_select(page)) == after)
    # The browser runtime is restarted after a stop; the next run must still work.
    page.get_by_role("button", name="Quick preset").click()
    page.get_by_role("button", name="Run tests").click()
    checks.check("a run after a stop completes", _wait_for_run(page) == "Finished")
    second = [r for r in _options(_run_select(page)) if r not in after]
    if second:
        page.get_by_role("button", name=re.compile(r"Delete saved run: .*")).first.click()
        page.get_by_role("button", name="Delete", exact=True).click()
        page.wait_for_timeout(300)
        checks.check("a saved run can be deleted", second[0] not in _options(_run_select(page)))

    # ------------------------------------------------------------ switching runs and reload
    _go(page, base, "reports")
    page.wait_for_timeout(300)
    _run_select(page).select_option(run_id)
    run_text = _main(page)
    _run_select(page).select_option(f"sample-{RUN_SUITE}")
    page.wait_for_timeout(300)
    sample_text = _main(page)
    checks.check("switching runs changes the report", run_text != sample_text)
    _run_select(page).select_option(run_id)
    page.reload()
    page.wait_for_selector("main h1", timeout=STEP_TIMEOUT_MS)
    _wait_select(page, f"s => s.value === '{run_id}'")
    checks.check(
        "a reload keeps the page, the suite and the run",
        _h1(page) == "Reports"
        and _suite_select(page).input_value() == RUN_SUITE
        and _run_select(page).input_value() == run_id,
    )

    # ------------------------------------------------------------ failure exploration
    page.goto(f"{base}#/failures?run={urllib.parse.quote(run_id)}")
    page.wait_for_selector("main table tbody tr", timeout=STEP_TIMEOUT_MS)
    rows = page.locator("main table tbody tr")
    total = rows.count()
    checks.check(
        "the failure explorer lists the run's failures",
        total > 0,
        f"{total} rows on the first page",
    )
    checks.check(
        "the explorer's run list holds only runs of the suite shown",
        set(_options(_labelled_select(page, "Run"))) <= set(_options(_run_select(page))),
    )
    _shot(page, shots, "failures")
    _labelled_select(page, "Target").select_option(label="Naive baseline")
    page.wait_for_timeout(300)
    texts = rows.all_inner_texts()
    checks.check(
        "the target filter keeps only that target",
        bool(texts) and all("Naive baseline" in t for t in texts),
    )
    _labelled_select(page, "Target").select_option(index=0)
    _labelled_select(page, "Stage").select_option(label="Retrieval")
    page.wait_for_timeout(300)
    texts = rows.all_inner_texts()
    checks.check(
        "the stage filter keeps only that stage",
        all("Retrieval" in t for t in texts),
        f"{len(texts)} rows",
    )
    _labelled_select(page, "Stage").select_option(index=0)
    search = page.get_by_label("Search failures")
    search.fill("no such failure text")
    search.press("Enter")
    page.wait_for_timeout(300)
    checks.check(
        "a search with no match shows an empty state",
        rows.count() == 0 or "No failures" in _main(page),
    )
    search.fill("")
    search.press("Enter")
    page.get_by_role("button", name="Fact × edit matrix").click()
    page.wait_for_timeout(300)
    checks.check(
        "the fact × edit matrix opens",
        page.get_by_role("button", name="Fact × edit matrix").get_attribute("aria-pressed")
        == "true",
    )
    if shots:
        _shot(page, shots, "failure-matrix")
    page.get_by_role("button", name="List").click()
    page.wait_for_selector("main table tbody tr", timeout=STEP_TIMEOUT_MS)
    first_link = rows.first.get_by_role("link").first
    first_id = first_link.inner_text().strip()
    first_link.click()
    page.wait_for_url(re.compile(r"#/failures/"))
    page.wait_for_selector("main h1", timeout=STEP_TIMEOUT_MS)
    checks.check("a failure opens in detail", _h1(page).startswith(f"{first_id} · "), _h1(page))

    # ------------------------------------------------------------ replay and shrink
    page.get_by_role("button", name="Replay").click()
    replay = page.get_by_text(re.compile(r"^(Reproduced|Not reproduced|Did not reproduce)"))
    replay.first.wait_for(timeout=RUN_TIMEOUT_MS)
    checks.check("replay reproduces the failure byte for byte", "byte-identical" in _main(page))
    page.get_by_role("button", name="Shrink").click()
    page.get_by_text(re.compile(r"Shrunk to")).first.wait_for(timeout=RUN_TIMEOUT_MS)
    checks.check(
        "shrink finds a smaller case",
        "Shrunk to" in _main(page),
        re.search(r"Shrunk to[^.]*", _main(page)).group(0),
    )  # type: ignore[union-attr]
    _shot(page, shots, "failure-detail", full=True)
    case = _download(page, lambda: page.get_by_role("button", name="Download case").click(), work)
    data = json.loads(case.read_text(encoding="utf-8"))
    checks.check(
        "the case downloads as replayable JSON",
        isinstance(data, dict) and "documents" in json.dumps(data)[:100000],
    )

    # ------------------------------------------------------------ reports: export and import
    _go(page, base, "reports")
    _shot(page, shots, "reports", full=True)
    report_path = _download(
        page, lambda: page.get_by_role("button", name="JSON", exact=True).click(), work
    )
    report = json.loads(report_path.read_text(encoding="utf-8"))
    checks.check(
        "the JSON report downloads",
        report.get("format") == "docstress-report" or "results" in report,
    )
    csv_path = _download(
        page, lambda: page.get_by_role("button", name="CSV", exact=True).click(), work
    )
    table = list(csv.reader(io.StringIO(csv_path.read_text(encoding="utf-8"))))
    checks.check(
        "the CSV export has one row per test",
        len(table) - 1 == len(report["results"]),
        f"{len(table) - 1} rows",
    )
    page.evaluate("window.__printed = false; window.print = () => { window.__printed = true; }")
    page.get_by_role("button", name="Print / PDF").click()
    checks.check("'Print / PDF' opens the print dialog", page.evaluate("window.__printed") is True)

    file_input = page.locator("main input[type=file]")
    file_input.set_input_files(str(report_path))
    page.get_by_text("Already open").first.wait_for(timeout=STEP_TIMEOUT_MS)
    checks.check("importing an open report says it is already open", True)
    changed = dict(report)
    changed["results"] = report["results"][: max(1, len(report["results"]) // 2)]
    imported = work / "imported-report.json"
    imported.write_text(json.dumps(changed), encoding="utf-8")
    runs_before = len(_options(_run_select(page)))
    file_input.set_input_files(str(imported))
    page.get_by_text("Report opened").first.wait_for(timeout=STEP_TIMEOUT_MS)
    checks.check(
        "a new report file opens as a run", len(_options(_run_select(page))) == runs_before + 1
    )
    broken = work / "broken.json"
    broken.write_text('{"format": "something else"}', encoding="utf-8")
    file_input.set_input_files(str(broken))
    page.get_by_text("Could not open the report").first.wait_for(timeout=STEP_TIMEOUT_MS)
    checks.check("an invalid file is refused with a message", True)

    # ------------------------------------------------------------ analytics
    _run_select(page).select_option(f"sample-{RUN_SUITE}")
    _go(page, base, "analytics")
    rate = page.get_by_role("button", name="Failure rate", exact=True)
    rate.click()
    checks.check(
        "the measure switches to failure rate", rate.get_attribute("aria-pressed") == "true"
    )
    naive = page.get_by_role("checkbox", name="Naive baseline")
    shown = page.locator("main").get_by_text("Naive baseline").count()
    naive.uncheck()
    page.wait_for_timeout(200)
    checks.check(
        "a target can be hidden from the charts",
        page.locator("main").get_by_text("Naive baseline").count() < shown,
    )
    naive.check()
    cells = page.locator("main button[aria-label*='tests fail first at this stage']")
    labels = cells.evaluate_all("cells => cells.map(c => c.getAttribute('aria-label'))")
    # A cell with failures: an empty cell has nothing to open.
    busy = next(i for i, text in enumerate(labels) if re.search(r": [1-9]\d* of ", text))
    cell = cells.nth(busy)
    cell.hover()
    page.wait_for_timeout(200)
    checks.check("a heatmap cell shows a tooltip on hover", page.get_by_role("tooltip").count() > 0)
    page.mouse.move(0, 0)
    _shot(page, shots, "analytics", full=True)
    cell.click()
    page.wait_for_url(re.compile(r"#/failures\?.*family=.*stage="))
    checks.check("a heatmap cell opens its failures", _h1(page) == "Failure Explorer", page.url)

    # ------------------------------------------------------------ keyboard
    _go(page, base, "failures")
    page.reload()  # a fresh page: focus starts at the top
    page.wait_for_selector("main h1", timeout=STEP_TIMEOUT_MS)
    page.keyboard.press("Tab")
    checks.check(
        "keyboard: the first Tab reaches 'Skip to content'",
        page.evaluate("document.activeElement.textContent.trim()") == "Skip to content",
    )
    page.keyboard.press("Enter")
    page.wait_for_timeout(300)
    checks.check(
        "keyboard: 'Skip to content' moves focus into the page and keeps the address",
        page.evaluate("location.hash") == "#/failures"
        and page.evaluate("!!document.activeElement.closest('main')"),
        page.evaluate("location.hash + ' ' + document.activeElement.tagName"),
    )
    page.locator("body").click(position={"x": 5, "y": 5})
    page.keyboard.press("/")
    checks.check(
        "keyboard: '/' focuses the failure search",
        page.evaluate("document.activeElement.getAttribute('type')") == "search"
        or "Search" in (page.evaluate("document.activeElement.placeholder") or ""),
    )
    _go(page, base, "analytics")
    cell = page.locator(".ds-hm-cell:not(:disabled)").filter(has_text=re.compile(r"[1-9]")).first
    cell.focus()
    checks.check(
        "keyboard: a heatmap cell shows its tooltip on focus", page.locator(".ds-tip").count() > 0
    )
    page.keyboard.press("Enter")
    page.wait_for_url(re.compile(r"#/failures"), timeout=STEP_TIMEOUT_MS)
    checks.check(
        "keyboard: Enter on a heatmap cell opens its failures", _h1(page) == "Failure Explorer"
    )

    # ------------------------------------------------------------ themes
    _go(page, base, "settings")
    page.get_by_role("button", name="Light", exact=True).click()
    checks.check(
        "the light theme applies",
        page.evaluate("document.documentElement.dataset.theme") == "light",
    )
    _go(page, base, "overview")
    _shot(page, shots, "overview-light")
    _go(page, base, "settings")
    page.get_by_role("button", name="Dark", exact=True).click()
    checks.check(
        "the dark theme applies", page.evaluate("document.documentElement.dataset.theme") == "dark"
    )


def phone(page: Any, base: str, checks: Checks, shots: Path | None) -> None:
    for route, title in PAGES.items():
        _go(page, base, route)
        page.wait_for_timeout(400)
        ok, detail = _no_overflow(page)
        checks.check(f"phone: '{title}' fits the screen width", ok and _h1(page) == title, detail)
        if shots and route in {"overview", "failures"}:
            _shot(page, shots, f"mobile-{route}")
    page.get_by_role("button", name="Open menu").click()
    nav = page.get_by_role("navigation", name="Main")
    nav.get_by_role("link", name="Reports").click()
    page.wait_for_url(re.compile(r"#/reports"))
    checks.check("phone: the menu opens and navigates", _h1(page) == "Reports")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    where = parser.add_mutually_exclusive_group()
    where.add_argument("--url", help="test this deployed demo instead of the local build")
    where.add_argument("--local", action="store_true", help="test the local app (docstress ui)")
    parser.add_argument("--screenshots", type=Path, help="save screenshots of each page here")
    parser.add_argument("--headed", action="store_true")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("This check needs playwright: pip install playwright && playwright install chromium")
        return 2

    mode = "local" if args.local else "browser"
    dist = LOCAL_DIST if args.local else BROWSER_DIST
    if not args.url and not (dist / "docstress.html").is_file():
        print(f"Build the app first: {dist} is missing (see the docstring of this script).")
        return 2
    if not args.url and not args.local and not (dist / "runtime" / "manifest.json").is_file():
        print("The in-browser runtime is missing: python scripts/build_browser_runtime.py build")
        return 2
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)

    checks = Checks()
    work = Path(tempfile.mkdtemp(prefix="docstress-e2e-"))
    server = site = None
    with contextlib.ExitStack() as stack:
        if args.url:
            base = args.url if args.url.endswith("/") else f"{args.url}/"
        elif args.local:
            base = stack.enter_context(_local_app())
        else:
            server, base, site = _serve_static(dist)
        own = urllib.parse.urlsplit(base).netloc
        requests: list[tuple[str, str]] = []
        console: list[str] = []
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=not args.headed)
                context = browser.new_context(viewport=DESKTOP, accept_downloads=True)
                context.on("request", lambda r: requests.append((r.method, r.url)))
                page = context.new_page()
                page.on("console", lambda m: console.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: console.append(str(e)))
                try:
                    journey(page, base, mode, checks, args.screenshots, work)
                except Exception:
                    print("Page text at the error:\n" + page.inner_text("body")[:2000])
                    raise
                mobile = browser.new_context(
                    viewport=PHONE, is_mobile=True, has_touch=True, device_scale_factor=2
                )
                mobile.on("request", lambda r: requests.append((r.method, r.url)))
                phone(mobile.new_page(), base, checks, args.screenshots)
                mobile.close()
                context.close()
                browser.close()
        finally:
            shutil.rmtree(work, ignore_errors=True)
            if server is not None:
                server.shutdown()
            if site is not None:
                shutil.rmtree(site, ignore_errors=True)

    checks.check("no errors in the browser console", not console, "; ".join(console)[:500])
    allowed = {own, "127.0.0.1"} if mode == "local" else {own, CDN_HOST}
    hosts = {
        urllib.parse.urlsplit(url).netloc
        for _, url in requests
        if not url.startswith(("data:", "blob:"))
    }
    # The connection check contacts the stand-in instance on another local port.
    foreign = {h for h in hosts if h not in allowed and not h.startswith("127.0.0.1:")}
    checks.check(
        "the page contacts only its own host and the Pyodide CDN",
        not foreign,
        ", ".join(sorted(hosts)),
    )
    if mode == "browser":
        methods = {m for m, url in requests if urllib.parse.urlsplit(url).netloc in allowed}
        checks.check(
            "the in-browser demo sends nothing (GET requests only)",
            methods <= {"GET"},
            ", ".join(sorted(methods)),
        )
    print(f"\n{len(checks.results) - checks.failed} of {len(checks.results)} checks passed")
    return 1 if checks.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
