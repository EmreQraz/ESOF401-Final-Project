"""Application entry point.

`create_app()` builds a fully configured FastAPI application. Building the app
in a function (an "application factory") means every test can create its own
fresh app with its own empty store, which keeps tests independent.

Run locally with:  uvicorn app.main:app --port 8000
"""

import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.config import Settings
from app.logging_config import configure_logging
from app.routes import operations_router, task_router
from app.storage import TaskStore

logger = logging.getLogger(__name__)

# Operational endpoints are called automatically and very often (health checks,
# metric scrapes). They are left out of the request log to keep it readable.
UNLOGGED_PATHS = {"/health", "/metrics"}


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "Application started",
            extra={"version": settings.app_version, "max_tasks": settings.max_tasks},
        )
        yield
        logger.info("Application stopped")

    app = FastAPI(title="Task Management API", version=settings.app_version, lifespan=lifespan)

    # Shared objects, reachable from endpoints through request.app.state
    app.state.settings = settings
    app.state.store = TaskStore(max_tasks=settings.max_tasks)
    app.state.started_at = time.monotonic()

    app.include_router(task_router)
    app.include_router(operations_router)
    _register_request_logging(app)
    _register_exception_handlers(app)
    return app


def _register_request_logging(app: FastAPI) -> None:
    @app.middleware("http")
    async def log_request(request: Request, call_next) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        if request.url.path not in UNLOGGED_PATHS:
            logger.info(
                "Request completed",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": round((time.perf_counter() - start) * 1000, 2),
                },
            )
        return response


def _register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def log_validation_error(request: Request, exc: RequestValidationError) -> Response:
        # Only the location and type of each problem is logged, never the
        # submitted values, so user input does not leak into the logs.
        logger.warning(
            "Request validation failed",
            extra={
                "method": request.method,
                "path": request.url.path,
                "errors": [{"loc": err["loc"], "type": err["type"]} for err in exc.errors()],
            },
        )
        # Reuse FastAPI's standard 422 response body.
        return await request_validation_exception_handler(request, exc)

    @app.exception_handler(Exception)
    async def log_unhandled_error(request: Request, exc: Exception) -> Response:
        # Last line of defence for bugs: log the full traceback at ERROR level
        # and return a generic message instead of internal details.
        logger.error(
            "Unhandled error while processing request",
            extra={"method": request.method, "path": request.url.path},
            exc_info=exc,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error"},
        )


app = create_app()
