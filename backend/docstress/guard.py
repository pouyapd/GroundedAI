"""Keeps other web sites away from the local app (``docstress ui``).

The app binds to 127.0.0.1, so only this machine can connect. A web page open in the browser
could still use the browser to reach it:

* **DNS rebinding.** A page on a host name its owner controls can make that name resolve to
  127.0.0.1 and then read the API as the same origin (the runs, reports and the HTTP target URL).
  Every request must therefore be addressed to a loopback name in its ``Host`` header.
* **Cross-site requests.** A form or ``fetch`` on another site can POST to the app (to start a
  run against an HTTP target, for example). POST requests are refused when the browser marks
  them as cross-site or sends an ``Origin`` other than the app itself. Clients that are not
  browsers (curl, scripts) send neither header and are not affected.

Every response also tells the browser not to show the app inside a frame of another page.
"""

from __future__ import annotations

import json
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "[::1]"})
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
SECURITY_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"content-security-policy", b"frame-ancestors 'none'"),
    (b"referrer-policy", b"no-referrer"),
]


def host_name(host: str) -> str:
    """The name in a Host header without the port ("localhost:8770" -> "localhost")."""
    host = host.strip().lower()
    if host.startswith("["):
        return host.split("]", 1)[0] + "]"
    return host.rsplit(":", 1)[0]


class LocalOnlyMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        host = headers.get("host", "")
        if host_name(host) not in LOOPBACK_HOSTS:
            await _refuse(
                send,
                "DocStress answers only requests addressed to this computer "
                "(http://127.0.0.1 or http://localhost).",
            )
            return
        if scope["method"] in UNSAFE_METHODS and _cross_site(headers, host):
            await _refuse(send, "Requests from another web site are not accepted.")
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                message["headers"] = list(message.get("headers", [])) + SECURITY_HEADERS
            await send(message)

        await self.app(scope, receive, send_with_headers)


def _cross_site(headers: Headers, host: str) -> bool:
    origin = headers.get("origin")
    if origin is not None:
        parts = urlsplit(origin.strip().lower())
        return parts.scheme not in ("http", "https") or parts.netloc != host.strip().lower()
    return headers.get("sec-fetch-site") == "cross-site"


async def _refuse(send: Send, message: str) -> None:
    body = json.dumps({"detail": message}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 403,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                *SECURITY_HEADERS,
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
