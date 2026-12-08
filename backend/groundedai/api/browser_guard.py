"""Protection against requests that a browser sends on behalf of another web site (SEC-003).

Without an API key the server trusts every caller that can reach it, normally only this
machine. A web page the user opens could still make the browser send requests to it:

* **Cross-site requests.** A form or ``fetch`` on another site can POST to
  ``http://localhost:8000`` (an upload or a delete is a "simple" request that needs no CORS
  preflight). Unsafe requests (POST, PUT, PATCH, DELETE) are refused when the browser marks
  them as cross-site (``Sec-Fetch-Site: cross-site``) or sends an ``Origin`` that is neither
  this server nor one of the configured CORS origins. Clients that are not browsers (curl,
  scripts) send neither header and are not affected.
* **DNS rebinding.** A page on a host name the attacker controls can make that name resolve to
  127.0.0.1 and read the API as the same origin. Without an API key, the ``Host`` header must
  therefore be a loopback name or one of ``trusted_hosts``. With an API key, rebinding gains
  nothing: the page does not know the key.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from groundedai.observability.logging import request_id_var

UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "[::1]"})


def _host_name(host: str) -> str:
    """The host of a Host header without the port ("localhost:8000" -> "localhost")."""
    host = host.strip().lower()
    if host.startswith("["):
        return host.split("]", 1)[0] + "]"
    return host.rsplit(":", 1)[0] if host.count(":") == 1 else host


def _origin(url: str) -> str:
    parts = urlsplit(url.strip().lower())
    return f"{parts.scheme}://{parts.netloc}" if parts.scheme and parts.netloc else ""


class BrowserGuardMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        allowed_origins: Iterable[str],
        trusted_hosts: Iterable[str],
        check_host: bool,
    ):
        self.app = app
        self.allowed_origins = {_origin(origin) for origin in allowed_origins} - {""}
        self.trusted_hosts = {host.strip().lower() for host in trusted_hosts} | LOOPBACK_HOSTS
        self.check_host = check_host

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        host = headers.get("host", "")
        if self.check_host and _host_name(host) not in self.trusted_hosts:
            await _refuse(
                send,
                "untrusted_host",
                "This server has no API key and answers only requests addressed to this "
                "machine (localhost). To reach it by another name, set GROUNDEDAI_TRUSTED_HOSTS "
                "or configure an API key.",
            )
            return
        if scope["method"] in UNSAFE_METHODS and self._cross_site(headers, host):
            await _refuse(
                send,
                "cross_site_request",
                "Requests from another web site are not accepted. Use the GroundedAI web "
                "interface, or a client that is not a browser.",
            )
            return
        await self.app(scope, receive, send)

    def _cross_site(self, headers: Headers, host: str) -> bool:
        origin = headers.get("origin")
        if origin is not None:
            value = _origin(origin)
            if not value:  # "null": a sandboxed frame or a file
                return True
            if urlsplit(value).netloc == host.strip().lower():
                return False  # same origin: the bundled web interface
            return value not in self.allowed_origins
        return headers.get("sec-fetch-site") == "cross-site"


async def _refuse(send: Send, code: str, message: str) -> None:
    body = json.dumps(
        {
            "error": {
                "code": code,
                "message": message,
                "details": {},
                "request_id": request_id_var.get(),
            }
        }
    ).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 403,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
