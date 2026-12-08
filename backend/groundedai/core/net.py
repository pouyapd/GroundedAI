"""Network helpers."""

from __future__ import annotations

import ipaddress
from urllib.parse import urlsplit

_LOOPBACK_NAMES = frozenset({"localhost", "localhost.localdomain"})


def is_loopback_url(url: str) -> bool:
    """True if ``url`` points at this machine (localhost, 127.0.0.0/8 or ::1)."""
    host = (urlsplit(url).hostname or "").lower()
    if host in _LOOPBACK_NAMES:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def display_url(url: str) -> str:
    """The URL without user name, password, query or fragment, for messages and status pages
    (SEC-004): a model server URL may carry credentials ("http://user:token@host:11434")."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if ":" in host:
        host = f"[{host}]"  # IPv6
    port = f":{parts.port}" if parts.port else ""
    return f"{parts.scheme}://{host}{port}{parts.path}" if parts.scheme else host + port


def network_disclosure(url: str, sent: str) -> str:
    """A sentence for a status detail when a model server is reached over the network.

    Documents and questions then leave this machine; the operator chose the URL, and the status
    says so in plain words. Empty for loopback addresses.
    """
    if is_loopback_url(url):
        return ""
    return (
        " The Ollama server is at a network address, not on this machine's loopback interface,"
        f" so {sent} are sent to it."
    )


def http_client_options(url: str, timeout_s: float) -> dict[str, object]:
    """httpx options for a model server URL.

    Environment proxies (HTTP_PROXY/HTTPS_PROXY) are ignored for loopback
    addresses: a proxy cannot reach a server on this machine's loopback
    interface, and some proxy clients answer such requests with HTTP 503.
    """
    return {"timeout": timeout_s, "trust_env": not is_loopback_url(url)}
