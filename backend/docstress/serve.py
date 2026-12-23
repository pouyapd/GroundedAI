"""Expose any built-in target over the DocStress HTTP protocol (see targets/http.py).

Useful as a template for wrapping your own system, and to test the HTTP adapter end to end:

    docstress serve --target naive --port 8765
    docstress run --target http --url http://127.0.0.1:8765

Binds to 127.0.0.1 only. Standard library only.
"""

from __future__ import annotations

import base64
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from docstress.render import RenderedDocument
from docstress.targets import Target, target_factory


class _State:
    def __init__(self, name: str) -> None:
        self.name = name
        self.target: Target | None = None
        self.documents: list[RenderedDocument] = []
        self.opened = False

    def reset(self) -> None:
        if self.target is not None:
            self.target.close()
        self.target = target_factory(self.name)()
        self.documents = []
        self.opened = False

    def ready(self) -> Target:
        if self.target is None:
            self.target = target_factory(self.name)()
        if not self.opened:
            self.target.open(self.documents)
            self.opened = True
        return self.target


def make_server(target: str, host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    probe = target_factory(target)()
    if getattr(probe, "needs_truth", False):
        raise ValueError(f"{target} reads the ground truth and cannot be served")
    probe.close()
    state = _State(target)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            pass

        def _send(self, code: int, body: Any = None) -> None:
            raw = b"" if body is None else json.dumps(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            data: dict[str, Any] = json.loads(self.rfile.read(length) or b"{}")
            return data

        def do_POST(self) -> None:
            if self.path == "/reset":
                state.reset()
                self._send(200, {"ok": True})
            elif self.path == "/documents":
                body = self._body()
                pdf = base64.b64decode(body["pdf_base64"])
                state.documents.append(
                    RenderedDocument(body["filename"], body["title"], body["filename"], pdf, ())
                )
                state.opened = False
                self._send(200, {"ok": True})
            elif self.path == "/ask":
                if state.opened is False and state.target is not None:
                    state.target.close()
                    state.target = target_factory(state.name)()
                observation = state.ready().ask(self._body()["question"])
                self._send(200, observation.to_dict())
            else:
                self._send(404, {"error": "unknown path"})

        def do_GET(self) -> None:
            if self.path != "/extracted":
                self._send(404, {"error": "unknown path"})
                return
            pages = state.ready().extracted_pages()
            if pages is None:
                self._send(404, {"error": "not exposed"})
            else:
                self._send(200, pages)

    return ThreadingHTTPServer((host, port), Handler)
