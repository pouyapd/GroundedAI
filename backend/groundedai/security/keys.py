"""API keys, tenants and roles.

Two kinds of key exist:

* the **operator key** (``GROUNDEDAI_API_KEY``): owns the ``default`` tenant and may use the
  operator endpoints (metrics, bulk re-indexing, evaluation runs);
* **member keys** (``GROUNDEDAI_TENANT_API_KEYS``): each belongs to one tenant and sees only
  that tenant's documents. Several keys may share a tenant.

Member keys can be given in clear text (``acme=<key>``) or as the SHA-256 hex digest of the key
(``acme=sha256:<64 hex digits>``), so the configuration need not hold the key itself. Keys are
compared through their SHA-256 digests with :func:`hmac.compare_digest`, so comparison time does
not depend on how much of a key matches.

This module has no web-framework imports: the settings validate the key list with it.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass
from typing import Literal

DEFAULT_TENANT = "default"
TENANT_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
_DIGEST_RE = re.compile(r"^sha256:([0-9a-f]{64})$")

Role = Literal["admin", "member"]


def key_digest(key: str) -> bytes:
    return hashlib.sha256(key.encode("utf-8")).digest()


@dataclass(frozen=True, slots=True)
class TenantKey:
    tenant: str
    digest: bytes
    # Length of a key given in clear text; None when only its digest was configured.
    raw_length: int | None

    def matches(self, provided: str) -> bool:
        return bool(provided) and hmac.compare_digest(key_digest(provided), self.digest)


@dataclass(frozen=True, slots=True)
class Principal:
    """Who is calling: the tenant whose documents they see, and their role."""

    tenant: str
    role: Role
    # Short, non-reversible id of the key (or the client address without a key), used for
    # rate limiting and logs. Never the key itself.
    identity: str

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def parse_tenant_keys(value: str) -> list[TenantKey]:
    """Parse ``tenant=key`` / ``tenant=sha256:<hex>`` entries separated by commas.

    Raises ``ValueError`` with a message that never contains a key.
    """
    entries: list[TenantKey] = []
    seen: set[bytes] = set()
    for position, item in enumerate(part.strip() for part in value.split(",")):
        if not item:
            continue
        tenant, separator, secret = item.partition("=")
        tenant, secret = tenant.strip(), secret.strip()
        if not separator or not secret:
            raise ValueError(f"GROUNDEDAI_TENANT_API_KEYS entry {position + 1} is not tenant=key")
        if not TENANT_RE.match(tenant):
            raise ValueError(
                f"GROUNDEDAI_TENANT_API_KEYS entry {position + 1}: a tenant name has 1-40 "
                "lower-case letters, digits, '-' or '_' and starts with a letter or digit"
            )
        digest_match = _DIGEST_RE.match(secret)
        if digest_match:
            digest, raw_length = bytes.fromhex(digest_match.group(1)), None
        else:
            digest, raw_length = key_digest(secret), len(secret)
        if digest in seen:
            raise ValueError(f"GROUNDEDAI_TENANT_API_KEYS entry {position + 1} repeats a key")
        seen.add(digest)
        entries.append(TenantKey(tenant=tenant, digest=digest, raw_length=raw_length))
    return entries


def identity_for_key(key: str) -> str:
    return "key:" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
