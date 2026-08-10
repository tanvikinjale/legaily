"""Shared instances of the cost guards, plus the route dependencies.

The guards themselves are in app/core/limits.py; this module owns the single
process-wide instances and wires them to FastAPI.

Two dependencies rather than one because the routers use different error
shapes and that split is deliberate (see app/main.py): /ask answers with
{"detail": ...}, everything under /api/* answers with {"error": ...}. A
single dependency would have to pick one and silently break the other's
contract.
"""
import logging

from fastapi import Depends, HTTPException, Request

from app.core.config import settings
from app.core.errors import ApiError
from app.core.limits import DailyBudget, RateLimiter

logger = logging.getLogger(__name__)

rate_limiter = RateLimiter(
    max_requests=settings.rate_limit_requests,
    window_seconds=settings.rate_limit_window_seconds,
)

# Counts billed Indian Kanoon calls. Consumed in kanoon._request, which is
# the only place an outbound call is made — so a cache hit costs nothing and
# takes nothing from the day's allowance.
kanoon_budget = DailyBudget(limit=settings.indian_kanoon_daily_call_cap)

_MESSAGE = "Too many requests. Please wait a moment and try again."


def client_key(request: Request) -> str:
    """Identify the caller for rate-limiting purposes.

    X-Forwarded-For is only consulted when trust_proxy_headers is on. Reading
    it unconditionally would make the limiter trivially bypassable: any
    caller could send a different value each request and get a fresh bucket.
    """
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _check(request: Request) -> float:
    retry_after = rate_limiter.check(client_key(request))
    if retry_after is None:
        return 0.0
    logger.warning("Rate limit hit by %s on %s", client_key(request), request.url.path)
    return retry_after


async def rate_limit_detail(request: Request) -> None:
    """For /ask, which answers with FastAPI's {"detail": ...} shape."""
    retry_after = _check(request)
    if retry_after:
        raise HTTPException(
            status_code=429,
            detail=_MESSAGE,
            headers={"Retry-After": str(int(retry_after) + 1)},
        )


async def rate_limit_error(request: Request) -> None:
    """For /api/cases/*, which answers with the {"error": ...} shape."""
    retry_after = _check(request)
    if retry_after:
        raise ApiError(429, _MESSAGE, headers={"Retry-After": str(int(retry_after) + 1)})


RateLimitDetail = Depends(rate_limit_detail)
RateLimitError = Depends(rate_limit_error)
