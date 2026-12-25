"""Any system that speaks a three-call JSON protocol over HTTP.

DocStress never assumes what a remote system does inside; whatever it does not return is
reported as unobservable.

``POST {base}/reset``      start from an empty collection (no body);
``POST {base}/documents``  ``{"filename", "title", "pdf_base64"}`` -> anything 2xx;
``POST {base}/ask``        ``{"question"}`` -> ``{"answer": str | null, "abstained": bool,
                            "passages"?: [{"filename", "pages", "text"}],
                            "citations"?: [{"filename", "page"}], "warned"?: bool}``;
``GET  {base}/extracted``  optional: ``{filename: [page text, ...]}``; 404 = not exposed.

Only the Python standard library is used. Each target instance calls ``/reset`` on open, so the
remote system must be a test instance: never point this at a production service.
"""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Sequence
from typing import Any

from docstress.render import RenderedDocument
from docstress.targets.base import Observation, Target


def check_url(url: str) -> str:
    """The base URL of an HTTP target, or ValueError with a message for the user.

    Every path that builds the target goes through this check: runs, replays and shrinking of
    case files, the command line and the local app.
    """
    parsed = urllib.parse.urlsplit(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Enter a full URL that starts with http:// or https://")
    if parsed.username or parsed.password:
        raise ValueError(
            "Do not put credentials in the URL: DocStress sends no secrets. "
            "Put an authenticating proxy in front of a test instance instead."
        )
    return url.strip().rstrip("/")


class HttpTarget(Target):
    name = "http"

    def __init__(self, url: str, timeout: float = 60.0) -> None:
        self.url = check_url(url)
        self.timeout = timeout

    def describe(self) -> dict[str, Any]:
        return {"name": self.name, "url": self.url}

    def _call(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(  # noqa: S310 - the scheme is checked in __init__
            f"{self.url}{path}",
            data=data,
            method=method,
            headers={"Content-Type": "application/json"} if data is not None else {},
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310
            raw = response.read()
        return json.loads(raw) if raw else None

    def open(self, documents: Sequence[RenderedDocument]) -> None:
        self._call("POST", "/reset")
        for document in documents:
            self._call(
                "POST",
                "/documents",
                {
                    "filename": document.filename,
                    "title": document.title,
                    "pdf_base64": base64.b64encode(document.pdf).decode("ascii"),
                },
            )

    def ask(self, question: str) -> Observation:
        data = self._call("POST", "/ask", {"question": question})
        return Observation.from_dict(
            {
                "answer": data.get("answer"),
                "abstained": bool(data.get("abstained")),
                "passages": data.get("passages"),
                "citations": data.get("citations"),
                "warned": data.get("warned"),
                "detail": data.get("detail", {}),
            }
        )

    def extracted_pages(self) -> dict[str, list[str]] | None:
        try:
            data = self._call("GET", "/extracted")
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            raise
        return {str(k): [str(p) for p in v] for k, v in data.items()}
