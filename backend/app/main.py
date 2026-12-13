"""FastAPI application entrypoint, security middleware, IP rate limiter, and logging."""

import time
import uuid
from collections import defaultdict, deque
from threading import Lock

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, get_logger, request_id_ctx

_ip_hits: dict[str, deque[float]] = defaultdict(deque)
_ip_lock = Lock()


def reset_ip_rate_limiter() -> None:
    """Clear in-memory IP burst buckets (used in test fixtures)."""
    with _ip_lock:
        _ip_hits.clear()


def _check_auth_ip_limit(
    *, client_ip: str, path: str, max_requests: int, window_seconds: int
) -> int | None:
    """Return retry-after seconds if IP exceeded burst threshold on auth endpoints."""
    now = time.monotonic()
    key = f"{client_ip}:{path}"
    with _ip_lock:
        bucket = _ip_hits[key]
        cutoff = now - window_seconds
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= max_requests:
            retry_after = max(1, int(window_seconds - (now - bucket[0])))
            return retry_after
        bucket.append(now)
    return None


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = settings_override or get_settings()
    configure_logging(settings.LOG_LEVEL)
    logger = get_logger(__name__)

    expose_docs = settings.APP_ENV != "production" or settings.EXPOSE_API_DOCS_IN_PROD
    docs_url = f"{settings.API_V1_PREFIX}/docs" if expose_docs else None
    openapi_url = f"{settings.API_V1_PREFIX}/openapi.json" if expose_docs else None

    app = FastAPI(
        title=settings.APP_NAME,
        version="0.1.0",
        docs_url=docs_url,
        redoc_url=None,
        openapi_url=openapi_url,
    )
    if settings_override is not None:
        app.dependency_overrides[get_settings] = lambda: settings_override

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Company-ID", "X-Request-ID"],
    )

    auth_rate_paths = {
        f"{settings.API_V1_PREFIX}/auth/otp/request",
        f"{settings.API_V1_PREFIX}/auth/otp/verify",
    }

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = request_id_ctx.set(req_id)
        start = time.perf_counter()
        try:
            if request.method == "POST" and request.url.path in auth_rate_paths:
                client_ip = request.client.host if request.client else "unknown"
                retry_after = _check_auth_ip_limit(
                    client_ip=client_ip,
                    path=request.url.path,
                    max_requests=settings.AUTH_IP_RATE_LIMIT_REQUESTS,
                    window_seconds=settings.AUTH_IP_RATE_LIMIT_WINDOW_SECONDS,
                )
                if retry_after is not None:
                    logger.warning(
                        "auth_ip_rate_limited",
                        path=request.url.path,
                        client_ip=client_ip,
                        retry_after=retry_after,
                    )
                    resp = JSONResponse(
                        status_code=429,
                        content={
                            "detail": {
                                "code": "AUTH_IP_RATE_LIMITED",
                                "message": "Too many authentication requests from this client IP.",
                            }
                        },
                        headers={"Retry-After": str(retry_after)},
                    )
                    resp.headers["X-Request-ID"] = req_id
                    return resp

            response = await call_next(request)
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            response.headers["X-Request-ID"] = req_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
            if not (
                request.url.path.endswith("/docs") or request.url.path.endswith("/openapi.json")
            ):
                response.headers.setdefault(
                    "Content-Security-Policy",
                    "default-src 'none'; frame-ancestors 'none'",
                )
            if request.url.path.startswith(settings.API_V1_PREFIX):
                response.headers.setdefault("Cache-Control", "no-store")
            if settings.APP_ENV == "production":
                response.headers["Strict-Transport-Security"] = (
                    "max-age=31536000; includeSubDomains"
                )

            if duration_ms >= settings.SLOW_REQUEST_WARN_MS:
                logger.warning(
                    "slow_http_request",
                    method=request.method,
                    path=request.url.path,
                    status_code=response.status_code,
                    duration_ms=duration_ms,
                )
            else:
                logger.info(
                    "http_request",
                    method=request.method,
                    path=request.url.path,
                    status_code=response.status_code,
                    duration_ms=duration_ms,
                )
            return response
        finally:
            request_id_ctx.reset(token)

    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    return app


app = create_app()
