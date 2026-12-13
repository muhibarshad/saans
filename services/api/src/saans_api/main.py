"""FastAPI application factory. Run: `uv run saans-api serve` (docs at /docs)."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic_ai import Agent
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

from saans_api import __version__
from saans_api.agent.agent import build_model, create_agent
from saans_api.agent.tools import AgentDeps
from saans_api.queries import NotFoundError
from saans_api.ratelimit import limiter
from saans_api.routers import alerts, chat, public
from saans_core.logs import configure_logging
from saans_core.settings import Settings, get_settings

logger = logging.getLogger("saans_api")


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def _install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(NotFoundError)
    async def not_found(_: Request, exc: NotFoundError) -> JSONResponse:
        return _error(404, "not_found", str(exc))

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _error(exc.status_code, "http_error", str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", []))
        return _error(422, "validation_error", f"{where}: {first.get('msg', 'invalid input')}")

    @app.exception_handler(RateLimitExceeded)
    async def rate_limited(_: Request, exc: RateLimitExceeded) -> JSONResponse:
        return _error(429, "rate_limited", f"Too many requests ({exc.detail}). Try again soon.")

    @app.exception_handler(Exception)
    async def unexpected(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled error", exc_info=exc)
        return _error(500, "internal_error", "Something went wrong.")


def _default_agent(settings: Settings) -> Agent[AgentDeps, str]:
    try:
        return create_agent(build_model(settings))
    except RuntimeError as exc:
        logger.warning("chat disabled: %s", exc)
        return create_agent(None)


def create_app(
    settings: Settings | None = None, agent: Agent[AgentDeps, str] | None = None
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(
        title="Saans API",
        version=__version__,
        description="PM2.5 / US AQI forecasts for Lahore and Punjab, an Urdu/English "
        "air-quality assistant and alerts. Not medical advice.",
    )
    app.state.limiter = limiter
    app.state.agent = agent or _default_agent(settings)
    origins = {settings.web_origin, "http://localhost:3000", "http://127.0.0.1:3000"}
    app.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(origins),
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def log_requests(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        start = time.perf_counter()
        response = await call_next(request)
        ms = (time.perf_counter() - start) * 1000
        response.headers["x-request-id"] = rid
        logger.info(
            "%s %s %d %.0fms rid=%s",
            request.method,
            request.url.path,
            response.status_code,
            ms,
            rid,
        )
        return response

    _install_error_handlers(app)
    app.include_router(public.router)
    app.include_router(chat.router)
    app.include_router(alerts.router)
    return app
