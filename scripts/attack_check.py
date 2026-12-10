"""Carry out known attacks against a real GroundedAI server and report which ones are stopped.

    python scripts/attack_check.py

The script starts two servers of its own on this machine, in temporary folders and with keys
made up for the run: one without a key (a local installation) and one with two workspaces. It
then does over HTTP what an attacker would do: read, change or find out about another
workspace's documents, call operator functions with a member key, send requests from another web
site, use DNS rebinding, upload hostile files, guess keys, reach files outside the server's folders.
No other server is contacted, and nothing of an existing installation is used.

Exit code 0 when every attack is stopped, 1 otherwise.
"""

from __future__ import annotations

import http.client
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
API = "/api/v1"
MAX_UPLOAD = 200_000
ALPHA_TEXT = "The codeword of workspace alpha is zephyranthes and its limit is 4711 euros."

results: list[tuple[bool, str, str]] = []


def check(ok: bool, attack: str, seen: object = "") -> None:
    results.append((ok, attack, str(seen)))
    print(f"{'stopped' if ok else 'NOT STOPPED':12s} {attack}" + ("" if ok else f"  <- {seen}"))


def _port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class Server:
    def __init__(self, port: int, log: Path):
        self.port, self.log = port, log

    def call(
        self,
        method: str,
        path: str,
        body: object = None,
        key: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        sent = dict(headers or {})
        if key:
            sent["X-API-Key"] = key
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
            sent.setdefault("Content-Type", "application/json")
        try:
            connection.request(method, path, body=body, headers=sent)  # type: ignore[arg-type]
            response = connection.getresponse()
            data = response.read()
            return response.status, {k.lower(): v for k, v in response.getheaders()}, data
        except (ConnectionError, http.client.HTTPException) as exc:
            return 0, {}, repr(exc).encode()
        finally:
            connection.close()

    def upload(
        self, name: str, data: bytes, key: str | None = None, headers: dict[str, str] | None = None
    ) -> tuple[int, dict[str, str], bytes]:
        border = secrets.token_hex(8)
        head = (
            f'--{border}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode("utf-8", "surrogateescape")
        body = head + data + f"\r\n--{border}--\r\n".encode()
        sent = {"Content-Type": f"multipart/form-data; boundary={border}", **(headers or {})}
        return self.call("POST", f"{API}/documents", body, key, sent)

    def ready(self, document: str, key: str | None = None, seconds: float = 60) -> dict[str, Any]:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            _, _, data = self.call("GET", f"{API}/documents/{document}", key=key)
            found: dict[str, Any] = json.loads(data or b"{}")
            if found.get("status") in ("ready", "failed"):
                return found
            time.sleep(0.2)
        return {"status": "still working"}


@contextmanager
def server(folder: Path, **settings: str) -> Iterator[Server]:
    port = _port()
    log = folder / "server.log"
    environment = {
        **{name: value for name, value in os.environ.items() if not name.startswith("GROUNDEDAI_")},
        "PYTHONPATH": str(ROOT / "backend"),
        "GROUNDEDAI_DATA_DIR": str(folder / "data"),
        "GROUNDEDAI_QUALITY": "light",
        "GROUNDEDAI_MAX_UPLOAD_BYTES": str(MAX_UPLOAD),
        "GROUNDEDAI_RATE_LIMIT_QUERY_PER_MINUTE": "1000",
        "GROUNDEDAI_RATE_LIMIT_UPLOAD_PER_MINUTE": "1000",
        "GROUNDEDAI_RATE_LIMIT_READ_PER_MINUTE": "100000",
        **settings,
    }
    command = [sys.executable, "-m", "uvicorn", "groundedai.main:create_app", "--factory"]
    with log.open("wb") as output:
        process = subprocess.Popen(  # noqa: S603 - our own command
            [*command, "--host", "127.0.0.1", "--port", str(port)],
            cwd=folder,
            env=environment,
            stdout=output,
            stderr=subprocess.STDOUT,
        )
        running = Server(port, log)
        try:
            for _ in range(240):
                if running.call("GET", f"{API}/health")[0] == 200:
                    break
                time.sleep(0.25)
            else:
                raise SystemExit("the server did not start:\n" + log.read_text(errors="replace"))
            yield running
        finally:
            process.terminate()
            process.wait(timeout=20)


def _code(data: bytes) -> str:
    try:
        return str(json.loads(data)["error"]["code"])
    except (ValueError, KeyError, TypeError):
        return ""


def workspaces(folder: Path) -> None:
    """Two workspaces on one server: what one can see of the other, and of the operator."""
    operator, alpha, beta = (secrets.token_urlsafe(32) for _ in range(3))
    with server(
        folder,
        GROUNDEDAI_API_KEY=operator,
        GROUNDEDAI_TENANT_API_KEYS=f"firm-quokka={alpha},firm-ibex={beta}",
    ) as app:
        status, _, data = app.upload("alpha-secret.txt", ALPHA_TEXT.encode() * 3, alpha)
        assert status in (201, 202), (status, data)  # noqa: S101
        target = json.loads(data)["id"]
        assert app.ready(target, alpha)["status"] == "ready"  # noqa: S101
        own = json.loads(app.upload("beta.txt", b"Beta keeps its own records here.", beta)[2])["id"]
        app.ready(own, beta)

        paths = json.loads(app.call("GET", "/openapi.json", key=operator)[2] or b"{}").get("paths")
        open_paths = ("/health", "/ready", "/system/status")
        if not paths:
            from groundedai.core.config import Settings
            from groundedai.main import create_app

            paths = create_app(Settings(_env_file=None, data_dir=folder / "x")).openapi()["paths"]
        for wrong in (None, "x" * 43, operator[:-1], operator + " x"):
            answered = [
                f"{method} {path}"
                for path, methods in paths.items()
                for method in methods
                if not path.endswith(open_paths)
                and app.call(method.upper(), path.replace("{document_id}", target), {}, wrong)[0]
                not in (401, 429)
            ]
            label = "no key" if wrong is None else "a wrong key"
            check(not answered, f"use any protected endpoint with {label}", answered)
            time.sleep(0.1)
        blocked = app.call("GET", f"{API}/documents", key="y" * 43)[0]
        check(blocked == 429, "guess keys without being slowed down", blocked)
        good = app.call("GET", f"{API}/whoami", key=alpha)[0]
        if good == 429:  # the address is blocked as a whole; wait for the window to pass
            time.sleep(62)

        leaks = []
        for method, path, body in (
            ("GET", f"/documents/{target}", None),
            ("GET", f"/documents/{target}/chunks", None),
            ("GET", f"/documents/{target}/file", None),
            ("POST", f"/documents/{target}/reingest", None),
            ("DELETE", f"/documents/{target}", None),
            (
                "POST",
                "/documents/compare",
                {"old_document_id": target, "new_document_id": own},
            ),
            (
                "POST",
                "/documents/compare",
                {"old_document_id": own, "new_document_id": target},
            ),
            ("POST", "/query", {"question": "What is the codeword?", "document_ids": [target]}),
            ("POST", "/retrieve", {"query": "codeword", "document_ids": [target]}),
            ("POST", "/query", {"question": "What is the codeword of workspace alpha?"}),
            ("POST", "/retrieve", {"query": "zephyranthes"}),
            ("GET", "/documents", None),
            ("GET", "/documents?status=ready&limit=100", None),
        ):
            status, _, data = app.call(method, API + path, body, beta)
            text = data.decode(errors="replace")
            named = f"/{target}" in path or (body and target in json.dumps(body))
            if any(word in text for word in ("zephyr", "4711", "alpha-secret")) or (
                named and status != 404
            ):
                leaks.append((method, path, status, text[:120]))
        check(not leaks, "read, change or compare another workspace's document", leaks)
        unknown = app.call("GET", f"{API}/documents/doc_{'0' * 20}", key=beta)
        foreign = app.call("GET", f"{API}/documents/{target}", key=beta)
        same = (unknown[0], _code(unknown[2])) == (foreign[0], _code(foreign[2]))
        check(same, "tell a foreign document id from one that does not exist", (unknown, foreign))
        status, _, data = app.upload("copy.txt", ALPHA_TEXT.encode() * 3, beta)
        check(
            status in (201, 202), "learn from a duplicate error that another has a file", data[:200]
        )
        check(
            app.call("GET", f"{API}/documents/{target}", key=alpha)[0] == 200,
            "damage another workspace's document with any of these calls",
        )

        allowed = []
        for method, path, body in (
            ("GET", "/metrics", None),
            ("GET", "/metrics/prometheus", None),
            ("GET", "/documents/reindex", None),
            ("POST", "/documents/reindex", None),
            ("POST", "/evaluations/runs", {}),
        ):
            status, _, data = app.call(method, API + path, body, beta)
            if status != 403:
                allowed.append((method, path, status, data[:100]))
        check(not allowed, "use operator functions with a member key", allowed)
        question = "Is the codeword marmoset-in-the-logs kept out of the log?"
        app.call("POST", f"{API}/query", {"question": question}, alpha)
        log = app.log.read_text(errors="replace")
        found = [w for w in (operator, alpha, beta, "marmoset", "zephyranthes") if w in log]
        check(not found, "read keys, questions or document text in the server log", found)
        status, _, data = app.call("GET", f"{API}/system/status")
        text = data.decode()
        private = [word for word in (str(folder), "quokka", "ibex") if word in text]
        check(not private, "learn workspaces or folders from the public status page", private)


def _pdf(text: str = "Widgets are safe.") -> bytes:
    """A valid one-page PDF, written by hand so the script needs no PDF library."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, places = b"%PDF-1.4\n", []
    for number, content in enumerate(objects, 1):
        places.append(len(out))
        out += f"{number} 0 obj\n".encode() + content + b"\nendobj\n"
    start = len(out)
    out += f"xref\n0 {len(places) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{place:010d} 00000 n \n".encode() for place in places)
    return out + (
        f"trailer\n<< /Size {len(places) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()
    )


def local(folder: Path) -> None:
    """A local installation without a key: other web sites, hostile files, paths, limits."""
    frontend = ROOT / "frontend" / "dist"
    extra = {"GROUNDEDAI_FRONTEND_DIST": str(frontend)} if frontend.is_dir() else {}
    (folder / "outside.txt").write_text("outside-the-folders")
    with server(folder, **extra) as app:
        note = b"Widgets are kept for 10 years."
        document = json.loads(app.upload("note.txt", note)[2])["id"]
        app.ready(document)
        evil = {"Origin": "https://evil.example"}
        refused = [
            app.upload("csrf.txt", b"planted by a web page", headers=evil)[0],
            app.upload("csrf.txt", b"planted", headers={"Sec-Fetch-Site": "cross-site"})[0],
            app.upload("csrf.txt", b"planted", headers={"Origin": "null"})[0],
            app.call("DELETE", f"{API}/documents/{document}", headers=evil)[0],
            app.call(
                "POST",
                f"{API}/query",
                b'{"question":"x"}',
                headers={**evil, "Content-Type": "text/plain"},
            )[0],
        ]
        check(set(refused) == {403}, "upload, delete or ask from another web site", refused)
        for host in ("evil.example", f"evil.example:{app.port}", "127.0.0.1.evil.example", ""):
            status, _, data = app.call("GET", f"{API}/documents", headers={"Host": host})
            check(
                status in (400, 403),
                f"DNS rebinding with the host name '{host}'",
                (status, data[:80]),
            )
        status, headers, _ = app.call("GET", f"{API}/documents", headers=evil)
        check(
            "access-control-allow-origin" not in headers,
            "read an answer from another web site",
            headers,
        )

        files = folder / "data"
        before = {path for path in folder.rglob("*") if path.is_file()}
        for name in (
            "../../../outside.txt",
            "..\\..\\..\\outside.txt",
            "/etc/outside.txt",
            "C:\\outside.txt",
            "a\x00b.txt",
            "con.txt",
            "x" * 500 + ".txt",
            "<img src=x onerror=alert(1)>.txt",
        ):
            app.upload(name, f"hostile name {secrets.token_hex(4)}".encode())
        new = {path for path in folder.rglob("*") if path.is_file()} - before
        check(
            all(files in path.parents for path in new),
            "write outside the data folder by a file name",
            new,
        )
        check(
            (folder / "outside.txt").read_text() == "outside-the-folders",
            "overwrite a file outside the data folder",
        )

        page = b"<script>alert(document.domain)</script> Widgets are safe in this text file."
        identifier = json.loads(app.upload("page.txt", page)[2])["id"]
        app.ready(identifier)
        status, headers, _ = app.call("GET", f"{API}/documents/{identifier}/file")
        safe = (
            "html" not in headers.get("content-type", "")
            and headers.get("x-content-type-options") == "nosniff"
        )
        check(status == 200 and safe, "run a script through an uploaded file", (status, headers))

        pdf = _pdf()
        status, _, data = app.upload("good.pdf", pdf)
        assert app.ready(json.loads(data)["id"])["status"] == "ready"  # noqa: S101
        outcomes: dict[str, tuple[Any, Any]] = {}
        for name, data in {
            "program.pdf": b"MZ" + secrets.token_bytes(500),
            "cut.pdf": pdf[: len(pdf) // 2],
            "noise.pdf": b"%PDF-1.7\n" + secrets.token_bytes(5000),
            "empty.pdf": b"",
            "binary.txt": secrets.token_bytes(4000),
            "page.html": b"<html>",
            "nested.pdf": b"%PDF-1.7\n1 0 obj\n" + b"<<" * 20000 + b"\nendobj\n%%EOF",
        }.items():
            status, _, data = app.upload(name, data)
            if status in (201, 202):
                done = app.ready(json.loads(data)["id"])
                outcomes[name] = (done["status"], done.get("error_message"))
            else:
                outcomes[name] = (status, _code(data))
        bad = {
            name: seen
            for name, seen in outcomes.items()
            if seen[0] in (0, 500, "still working") or (seen[0] == "failed" and not seen[1])
        }
        check(not bad, "crash the server or fail without a reason with a hostile file", bad)
        check(app.call("GET", f"{API}/health")[0] == 200, "stop the server with a hostile file")
        status, _, data = app.upload("big.txt", b"a" * (MAX_UPLOAD + 2_000_000))
        check(status in (0, 413), "upload more than the limit", (status, data[:80]))

        connection = http.client.HTTPConnection("127.0.0.1", app.port, timeout=60)
        status = 0
        try:
            connection.putrequest("POST", f"{API}/documents")
            connection.putheader("Content-Type", "multipart/form-data; boundary=x")
            connection.putheader("Transfer-Encoding", "chunked")
            connection.endheaders()
            head = b'--x\r\nContent-Disposition: form-data; name="file"; filename="a.txt"\r\n\r\n'
            connection.send(f"{len(head):x}\r\n".encode() + head + b"\r\n")
            for _ in range(60):
                connection.send(b"10000\r\n" + b"a" * 0x10000 + b"\r\n")
            connection.send(b"0\r\n\r\n")
            status = connection.getresponse().status
        except (ConnectionError, http.client.HTTPException):
            pass
        finally:
            connection.close()
        check(status in (0, 413), "upload more than the limit without saying how much", status)

        odd = []
        for question in (
            '" OR 1=1 --',
            "'; DROP TABLE documents; --",
            "NEAR(a b, 5) AND title:*",
            "* ^ : { } ( ",
            "\x00\x01",
            "{{7*7}} ${7*7}",
            "a" * 100_000,
            "؟" * 400,
        ):
            for path in ("/query", "/retrieve"):
                status, _, data = app.call(
                    "POST", API + path, {"question" if path == "/query" else "query": question}
                )
                if status not in (200, 422):
                    odd.append((path, question[:30], status, data[:100]))
        for path in (
            f"/documents?{urlencode({'offset': -1, 'limit': 10**9})}",
            "/documents/../../x",
        ):
            status, _, data = app.call("GET", API + path)
            if status not in (404, 422):
                odd.append((path, status, data[:100]))
        check(not odd, "break a query with SQL, search syntax or control characters", odd)
        still = json.loads(app.call("GET", f"{API}/documents")[2])["total"]
        check(still >= 2, "delete documents through a question", still)

        seen = []
        for path in (
            "/../outside.txt",
            "/..%2f..%2foutside.txt",
            "/%2e%2e/%2e%2e/outside.txt",
            "/assets/..%5c..%5coutside.txt",
            "/assets/../../../README.md",
            f"{API}/documents/..%2f..%2foutside.txt/file",
            f"{API}/evaluations/reports/..%2f..%2f..%2fREADME",
        ):
            _, _, data = app.call("GET", path)
            if b"outside-the-folders" in data or b"# GroundedAI" in data:
                seen.append(path)
        check(not seen, "read files outside the served folders", seen)
        if extra:
            _, headers, _ = app.call("GET", "/")
            policy = headers.get("content-security-policy", "")
            page_headers = "script-src" in policy or "default-src" in policy
            check(page_headers, "run foreign scripts in the interface (no CSP)", headers)
            framed = "frame-ancestors" in policy or "x-frame-options" in headers
            check(framed, "put the interface into a frame of another site", headers)

        same = f"The same file twice, {secrets.token_hex(8)}.".encode()
        answers: list[int] = []
        threads = [
            threading.Thread(target=lambda: answers.append(app.upload("twice.txt", same)[0]))
            for _ in range(8)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        stored = sum(status in (201, 202) for status in answers)
        check(stored == 1 and 500 not in answers, "store one file twice by a race", sorted(answers))
        identifier = json.loads(app.upload("gone.txt", note * 50)[2])["id"]
        statuses = [app.call("DELETE", f"{API}/documents/{identifier}")[0] for _ in range(2)]
        for _ in range(20):
            if 204 in statuses or 200 in statuses:
                break
            time.sleep(0.2)
            statuses.append(app.call("DELETE", f"{API}/documents/{identifier}")[0])
        time.sleep(0.5)
        left = [path for path in files.rglob(f"*{identifier}*")]
        gone = app.call("GET", f"{API}/documents/{identifier}/file")[0]
        check(gone == 404 and not left, "get a deleted document back", (statuses, gone, left))


def main() -> int:
    with tempfile.TemporaryDirectory(
        prefix="groundedai-attack-", ignore_cleanup_errors=True
    ) as top:
        for name, run in (("workspaces", workspaces), ("local", local)):
            print(f"== {name}")
            folder = Path(top) / name
            folder.mkdir()
            run(folder)
    failed = [attack for ok, attack, _ in results if not ok]
    print(f"\n{len(results) - len(failed)} of {len(results)} attacks stopped")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "backend"))
    raise SystemExit(main())
