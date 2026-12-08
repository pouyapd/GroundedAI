"""FastAPI dependencies: service access, authentication, roles and rate limits."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import Depends, Request, Security
from fastapi.security import APIKeyHeader

from groundedai.core.errors import Unauthorized
from groundedai.security.auth import API_KEY_HEADER, authenticate, client_address, require_admin
from groundedai.security.keys import Principal
from groundedai.security.rate_limit import Limit
from groundedai.services.container import Services

_api_key_header = APIKeyHeader(
    name=API_KEY_HEADER,
    auto_error=False,
    description="Required on /api/v1 endpoints when GROUNDEDAI_API_KEY is set.",
)


def get_services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


ServicesDep = Annotated[Services, Depends(get_services)]


def current_principal(
    request: Request,
    services: ServicesDep,
    _api_key: Annotated[str | None, Security(_api_key_header)] = None,
) -> Principal:
    """The authenticated caller. Wrong or missing keys are rate limited per client address,
    so guessing keys is slowed down as well as being refused."""
    settings = services.settings
    try:
        principal = authenticate(services.keys, request, settings)
    except Unauthorized:
        if settings.rate_limit_enabled:
            services.rate_limiter.check(
                "auth_failure",
                "ip:" + client_address(request, settings),
                Limit(settings.rate_limit_auth_failures_per_minute, 60.0),
            )
        raise
    request.state.principal = principal
    return principal


PrincipalDep = Annotated[Principal, Depends(current_principal)]


def require_api_key(principal: PrincipalDep) -> None:
    """Router-level guard: any valid key (or no key when authentication is off)."""


def require_operator(principal: PrincipalDep) -> None:
    """Operator endpoints (metrics, bulk re-indexing, evaluation runs)."""
    require_admin(principal)


RateScope = Literal["query", "upload", "read", "evaluation", "compare"]


def rate_limit(scope: RateScope) -> Callable[[Services, Principal], None]:
    def dependency(services: ServicesDep, principal: PrincipalDep) -> None:
        settings = services.settings
        if not settings.rate_limit_enabled:
            return
        limits = {
            "query": Limit(settings.rate_limit_query_per_minute, 60.0),
            "upload": Limit(settings.rate_limit_upload_per_minute, 60.0),
            "read": Limit(settings.rate_limit_read_per_minute, 60.0),
            "evaluation": Limit(settings.rate_limit_eval_per_hour, 3600.0),
            "compare": Limit(settings.rate_limit_compare_per_minute, 60.0),
        }
        services.rate_limiter.check(scope, principal.identity, limits[scope])

    return dependency
