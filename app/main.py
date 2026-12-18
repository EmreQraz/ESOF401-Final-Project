"""Application entry point.

`create_app()` builds a fully configured FastAPI application. Building the app
in a function (an "application factory") means every test can create its own
fresh app with its own empty store and its own metrics, which keeps tests
independent.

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
from app.metrics import Metrics, normalized_method, route_template
from app.models import TaskInput
from app.routes import operations_router, task_router
from app.storage import TaskStore

logger = logging.getLogger(__name__)

# Operational endpoints are called automatically and very often (Docker health
# checks, Prometheus scrapes). They are left out of the request log and the
# request metrics, so they do not distort the numbers for real user traffic.
UNOBSERVED_ROUTES = {"/health", "/metrics"}

# Parts of a validation error location that are safe to log: where the error
# is (body/path/query) and the names of fields this API defines. Any other
# string, such as the name of an unknown field, was chosen by the client and
# is replaced by "<unknown>".
SAFE_ERROR_LOCATION_PARTS = {"body", "path", "query", "header", "cookie", "task_id"} | set(TaskInput.model_fields)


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
    app.state.metrics = Metrics(app.state.store)
    app.state.started_at = time.monotonic()

    app.include_router(task_router)
    app.include_router(operations_router)
    _register_request_observer(app)
    _register_exception_handlers(app)
    return app


def _register_request_observer(app: FastAPI) -> None:
    """Record one metric sample and one log line for every request.

    This is the only place where requests are counted, so no request is counted
    twice. The `finally` block also runs when the endpoint raises an unexpected
    exception; such a request ends as HTTP 500 and is recorded as 500.
    """

    @app.middleware("http")
    async def observe_request(request: Request, call_next) -> Response:
        start = time.perf_counter()
        status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            route = route_template(request)
            if route not in UNOBSERVED_ROUTES:
                duration_seconds = time.perf_counter() - start
                method = normalized_method(request)
                app.state.metrics.observe_request(method, route, status_code, duration_seconds)
                # The route template is logged instead of the raw URL, because
                # the URL can contain arbitrary text typed by the client.
                logger.info(
                    "Request completed",
                    extra={
                        "method": method,
                        "route": route,
                        "status_code": status_code,
                        "duration_ms": round(duration_seconds * 1000, 2),
                    },
                )


def _register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def log_validation_error(request: Request, exc: RequestValidationError) -> Response:
        # Only the location and type of each problem is logged, never the
        # submitted values or client-chosen field names.
        logger.warning(
            "Request validation failed",
            extra={
                "method": normalized_method(request),
                "route": route_template(request),
                "errors": [{"loc": _safe_location(err["loc"]), "type": err["type"]} for err in exc.errors()],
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
            extra={"method": normalized_method(request), "route": route_template(request)},
            exc_info=exc,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error"},
        )


def _safe_location(location: tuple) -> list:
    """Keep known names and numeric positions; mask client-chosen names."""
    return [part if isinstance(part, int) or part in SAFE_ERROR_LOCATION_PARTS else "<unknown>" for part in location]


app = create_app()
