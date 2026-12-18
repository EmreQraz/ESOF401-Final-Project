"""Tests for the /metrics endpoint and the request metrics behind it.

The /metrics output is parsed with prometheus_client's own text parser, the
same format Prometheus reads, instead of searching the text by hand.
"""

import pytest
from prometheus_client.parser import text_string_to_metric_families

SENSITIVE_VALUE = "SECRET-user-input-9f3a"


def scrape(client) -> list:
    """Return all samples currently exposed on /metrics."""
    response = client.get("/metrics")
    assert response.status_code == 200
    return [sample for family in text_string_to_metric_families(response.text) for sample in family.samples]


def value(client, name: str, **labels) -> float:
    """Value of one sample, or 0 if it does not exist yet."""
    for sample in scrape(client):
        if sample.name == name and all(sample.labels.get(k) == v for k, v in labels.items()):
            return sample.value
    return 0.0


def total_requests(client) -> float:
    return sum(s.value for s in scrape(client) if s.name == "http_requests_total")


def requests_with(client, **labels) -> float:
    return value(client, "http_requests_total", **labels)


# --------------------------------------------------------------------------
# Endpoint and metric definitions
# --------------------------------------------------------------------------


def test_metrics_endpoint_uses_prometheus_text_format(client):
    response = client.get("/metrics")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain; version=")
    for name, kind in [
        ("http_requests_total", "counter"),
        ("http_request_duration_seconds", "histogram"),
        ("tasks_stored", "gauge"),
    ]:
        assert f"# TYPE {name} {kind}" in response.text


def test_new_app_starts_with_no_request_samples(client):
    assert total_requests(client) == 0
    assert value(client, "tasks_stored") == 0


# --------------------------------------------------------------------------
# Counting by route template and status code
# --------------------------------------------------------------------------


def test_successful_requests_are_counted_by_route_template(client):
    task = client.post("/tasks", json={"title": "Counted"}).json()
    client.get("/tasks")
    client.put(f"/tasks/{task['id']}", json={"title": "Changed"})
    client.delete(f"/tasks/{task['id']}")

    assert requests_with(client, method="POST", route="/tasks", status_code="201") == 1
    assert requests_with(client, method="GET", route="/tasks", status_code="200") == 1
    assert requests_with(client, method="PUT", route="/tasks/{task_id}", status_code="200") == 1
    assert requests_with(client, method="DELETE", route="/tasks/{task_id}", status_code="204") == 1


@pytest.mark.parametrize(
    ("method", "path", "body", "route", "status_code"),
    [
        ("PUT", "/tasks/999", {"title": "x"}, "/tasks/{task_id}", "404"),
        ("DELETE", "/tasks/999", None, "/tasks/{task_id}", "404"),
        ("PUT", "/tasks/abc", {"title": "x"}, "/tasks/{task_id}", "422"),
        ("POST", "/tasks", {"title": ""}, "/tasks", "422"),
        ("GET", "/no-such-page", None, "unmatched", "404"),
        ("GET", "/tasks/1", None, "/tasks/{task_id}", "405"),
    ],
)
def test_error_responses_are_counted_with_their_status_code(client, method, path, body, route, status_code):
    kwargs = {"json": body} if body is not None else {}
    response = client.request(method, path, **kwargs)

    assert response.status_code == int(status_code)
    assert requests_with(client, method=method, route=route, status_code=status_code) == 1
    assert total_requests(client) == 1


def test_capacity_limit_is_counted_as_503(make_client):
    client = make_client(max_tasks=1)
    client.post("/tasks", json={"title": "Fills the store"})
    client.post("/tasks", json={"title": "Rejected"})

    assert requests_with(client, route="/tasks", status_code="201") == 1
    assert requests_with(client, route="/tasks", status_code="503") == 1


def test_unexpected_error_is_counted_as_500(make_client, monkeypatch):
    client = make_client(raise_server_exceptions=False)

    def broken_list_all():
        raise RuntimeError("simulated storage failure")

    monkeypatch.setattr(client.app.state.store, "list_all", broken_list_all)
    assert client.get("/tasks").status_code == 500

    assert requests_with(client, method="GET", route="/tasks", status_code="500") == 1
    assert total_requests(client) == 1


# --------------------------------------------------------------------------
# No double counting, no operational traffic, bounded labels
# --------------------------------------------------------------------------


def test_each_request_is_counted_exactly_once(client):
    client.post("/tasks", json={"title": "One"})
    client.post("/tasks", json={"title": ""})  # 422
    client.get("/tasks")
    client.delete("/tasks/999")  # 404
    client.get("/nowhere")  # 404, unmatched

    assert total_requests(client) == 5
    assert value(client, "http_request_duration_seconds_count", method="POST", route="/tasks") == 2
    histogram_count = sum(s.value for s in scrape(client) if s.name == "http_request_duration_seconds_count")
    assert histogram_count == 5


def test_health_and_metrics_requests_are_not_counted(client):
    for _ in range(3):
        client.get("/health")
        client.get("/metrics")
    client.get("/tasks")

    samples = scrape(client)
    routes = {s.labels.get("route") for s in samples if s.name.startswith("http_request")}
    assert routes == {"/tasks"}
    assert total_requests(client) == 1


def test_labels_never_contain_raw_urls_or_user_input(client):
    for task_id in range(1, 21):
        client.put(f"/tasks/{task_id}", json={"title": "x"})
    client.get(f"/{SENSITIVE_VALUE}")
    client.put(f"/tasks/{SENSITIVE_VALUE}", json={"title": "x"})
    client.request("BREW", "/tasks")  # non-standard HTTP method

    response = client.get("/metrics")
    assert SENSITIVE_VALUE not in response.text
    assert "/tasks/1" not in response.text
    samples = [s for s in scrape(client) if s.name == "http_requests_total"]
    assert {s.labels["route"] for s in samples} == {"/tasks/{task_id}", "unmatched", "/tasks"}
    assert {s.labels["method"] for s in samples} == {"PUT", "GET", "other"}


# --------------------------------------------------------------------------
# Response time histogram and task gauge
# --------------------------------------------------------------------------


def test_response_time_histogram_has_buckets_sum_and_count(client):
    client.get("/tasks")

    samples = [s for s in scrape(client) if s.name.startswith("http_request_duration_seconds")]
    buckets = [s for s in samples if s.name.endswith("_bucket")]
    [count] = [s for s in samples if s.name.endswith("_count")]
    [total] = [s for s in samples if s.name.endswith("_sum")]
    assert count.value == 1
    assert total.value > 0
    assert any(s.labels["le"] == "+Inf" and s.value == 1 for s in buckets)
    assert all(s.labels["route"] == "/tasks" for s in samples)


def test_tasks_stored_gauge_follows_creates_and_deletes(client):
    first = client.post("/tasks", json={"title": "A"}).json()
    client.post("/tasks", json={"title": "B"})
    assert value(client, "tasks_stored") == 2

    client.delete(f"/tasks/{first['id']}")
    assert value(client, "tasks_stored") == 1


def test_each_app_has_its_own_registry(make_client):
    first = make_client()
    second = make_client()

    first.post("/tasks", json={"title": "Only in the first app"})

    assert total_requests(first) == 1
    assert value(first, "tasks_stored") == 1
    assert total_requests(second) == 0
    assert value(second, "tasks_stored") == 0
