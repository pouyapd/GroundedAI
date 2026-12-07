"""API-key authentication and authorisation.

When ``GROUNDEDAI_API_KEY`` is set, every ``/api/v1`` endpoint except health, readiness and
system status requires the ``X-API-Key`` header. Production mode refuses to start without a key
(see :class:`~groundedai.core.config.Settings`). See :mod:`groundedai.security.keys` for the
operator key, member keys and tenants.

Without any key (local development), every caller is the operator of the ``default`` tenant.
"""

from __future__ import annotations

from fastapi import Request

from groundedai.core.config import Settings
from groundedai.core.errors import Forbidden, Unauthorized
from groundedai.security.keys import (
    DEFAULT_TENANT,
    Principal,
    TenantKey,
    identity_for_key,
    key_digest,
    parse_tenant_keys,
)

API_KEY_HEADER = "X-API-Key"


class KeyRing:
    """The configured keys, parsed once."""

    def __init__(self, settings: Settings):
        admin = settings.api_key.get_secret_value() if settings.api_key else ""
        self._admin = TenantKey(DEFAULT_TENANT, key_digest(admin), len(admin)) if admin else None
        self._members = parse_tenant_keys(
            settings.tenant_api_keys.get_secret_value() if settings.tenant_api_keys else ""
        )

    @property
    def enabled(self) -> bool:
        return self._admin is not None

    def resolve(self, provided: str | None) -> Principal | None:
        """The principal for a key, or None if the key is wrong. Every configured key is
        compared, so the time taken does not tell which tenant (if any) a key is close to."""
        if not provided:
            return None
        found: Principal | None = None
        if self._admin is not None and self._admin.matches(provided):
            found = Principal(DEFAULT_TENANT, "admin", identity_for_key(provided))
        for entry in self._members:
            if entry.matches(provided) and found is None:
                found = Principal(entry.tenant, "member", identity_for_key(provided))
        return found


def client_address(request: Request, settings: Settings) -> str:
    if settings.trust_forwarded_for:
        forwarded = request.headers.get("x-forwarded-for", "")
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    return request.client.host if request.client else "unknown"


def authenticate(keys: KeyRing, request: Request, settings: Settings) -> Principal:
    """The caller's principal; raises :class:`Unauthorized` for a missing or wrong key."""
    if not keys.enabled:
        return Principal(DEFAULT_TENANT, "admin", "ip:" + client_address(request, settings))
    principal = keys.resolve(request.headers.get(API_KEY_HEADER))
    if principal is None:
        raise Unauthorized()
    return principal


def require_admin(principal: Principal) -> None:
    if not principal.is_admin:
        raise Forbidden("This endpoint needs the operator key.")
