"""Prometheus metrics for the application.

Prometheus regularly reads (scrapes) GET /metrics and stores the numbers as
time series. Every distinct combination of label values becomes its own time
series, so labels must only take a small, fixed set of values:

* the route template ("/tasks/{task_id}") is used, never the raw URL
  ("/tasks/42"), so each task id does not create a new series;
* unknown paths are grouped as "unmatched";
* unknown HTTP methods are grouped as "other".
"""

from fastapi import Request
from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram
from starlette.routing import Match

from app.storage import TaskStore

KNOWN_METHODS = frozenset({"GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"})
UNMATCHED_ROUTE = "unmatched"


class Metrics:
    """All metrics of one application instance, kept in their own registry.

    A separate registry per application (instead of prometheus_client's global
    default registry) means every test app starts with all counters at zero.
    """

    def __init__(self, store: TaskStore) -> None:
        self.registry = CollectorRegistry()

        # Counter: a number that only goes up. Rates are calculated from it in
        # Prometheus. Success and error counts come from the status_code label,
        # e.g. status_code=~"5.." for server errors.
        self.requests_total = Counter(
            "http_requests_total",
            "Total number of HTTP requests, by method, route template and status code.",
            ["method", "route", "status_code"],
            registry=self.registry,
        )

        # Histogram: counts requests in duration buckets (default: 5 ms to 10 s),
        # which allows percentiles such as the 95th percentile response time.
        self.request_duration_seconds = Histogram(
            "http_request_duration_seconds",
            "HTTP request duration in seconds, by method and route template.",
            ["method", "route"],
            registry=self.registry,
        )

        # Gauge: a value that can go up and down. It is read from the store at
        # the moment Prometheus scrapes, so it can never be out of date.
        self.tasks_stored = Gauge(
            "tasks_stored",
            "Number of tasks currently stored.",
            registry=self.registry,
        )
        self.tasks_stored.set_function(store.count)

    def observe_request(self, method: str, route: str, status_code: int, duration_seconds: float) -> None:
        self.requests_total.labels(method=method, route=route, status_code=str(status_code)).inc()
        self.request_duration_seconds.labels(method=method, route=route).observe(duration_seconds)


def route_template(request: Request) -> str:
    """Return the route pattern that matches the request, e.g. "/tasks/{task_id}".

    FastAPI stores the matched API route in the request scope during routing,
    also when the request then fails validation (422) or uses the wrong method
    (405). Routes FastAPI adds itself, such as /docs, are not stored there, so
    the top-level routes are checked as a fallback. Paths that match no route
    at all are grouped as "unmatched".
    """
    matched_route = request.scope.get("route")
    if matched_route is not None:
        return matched_route.path
    for route in request.app.router.routes:
        # Included routers have no single path; their routes were handled above.
        if not hasattr(route, "path"):
            continue
        match, _ = route.matches(request.scope)
        if match in (Match.FULL, Match.PARTIAL):
            return route.path
    return UNMATCHED_ROUTE


def normalized_method(request: Request) -> str:
    """Return the HTTP method, or "other" for non-standard methods."""
    return request.method if request.method in KNOWN_METHODS else "other"
