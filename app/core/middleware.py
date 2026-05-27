"""
HTTP middleware: rate limiting hook, security headers, request logging scaffold.

JWT validation is applied via FastAPI dependencies (`deps.py`) so routes opt-in explicitly.
"""

from __future__ import annotations

import logging
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.rate_limit import check_rate_limit

logger = logging.getLogger("talking_bi.http")


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Global soft rate limit by client IP (structure for Redis-backed extension).
    Skips health checks.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path in ("/health", "/docs", "/openapi.json", "/redoc"):
            return await call_next(request)
        client = request.client.host if request.client else "unknown"
        key = f"ip:{client}"
        if not check_rate_limit(key):
            return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429)
        return await call_next(request)


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Attach request id and simple timing for observability."""

    async def dispatch(self, request: Request, call_next) -> Response:
        rid = str(uuid.uuid4())
        request.state.request_id = rid
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("unhandled error request_id=%s path=%s", rid, request.url.path)
            raise
        dur_ms = (time.perf_counter() - start) * 1000
        response.headers["X-Request-ID"] = rid
        response.headers["X-Process-Time-ms"] = f"{dur_ms:.2f}"
        return response


def add_security_headers(response: Response) -> Response:
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    return response
