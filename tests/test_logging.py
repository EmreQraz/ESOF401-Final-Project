"""Tests for structured JSON logging.

pytest's `caplog` fixture captures every log record the application emits.
Each captured record is then formatted with the application's own
JsonFormatter, so the tests check exactly what would be written to stdout.
"""

import json
import logging

from fastapi.testclient import TestClient

from app.config import Settings
from app.logging_config import JsonFormatter, configure_logging
from app.main import create_app

SENSITIVE_VALUE = "SECRET-user-input-9f3a"


def app_logs(caplog) -> list[dict]:
    """Application log records (logger name starts with 'app'), as parsed JSON."""
    formatter = JsonFormatter()
    return [json.loads(formatter.format(record)) for record in caplog.records if record.name.startswith("app")]


def find(logs: list[dict], message: str) -> list[dict]:
    return [entry for entry in logs if entry["message"] == message]


# --------------------------------------------------------------------------
# Log levels
# --------------------------------------------------------------------------


def test_successful_operations_are_logged_at_info(caplog, client):
    task = client.post("/tasks", json={"title": "Logged"}).json()
    client.put(f"/tasks/{task['id']}", json={"title": "Logged again"})
    client.delete(f"/tasks/{task['id']}")

    logs = app_logs(caplog)
    for message in ("Task created", "Task updated", "Task deleted"):
        [entry] = find(logs, message)
        assert entry["level"] == "INFO"
        assert entry["task_id"] == task["id"]


def test_every_request_gets_an_info_request_log(caplog, client):
    client.post("/tasks", json={"title": "Timed"})

    [entry] = find(app_logs(caplog), "Request completed")
    assert entry["level"] == "INFO"
    assert entry["method"] == "POST"
    assert entry["route"] == "/tasks"
    assert entry["status_code"] == 201
    assert entry["duration_ms"] >= 0


def test_health_checks_are_not_written_to_the_request_log(caplog, client):
    client.get("/health")

    assert find(app_logs(caplog), "Request completed") == []


def test_missing_task_is_logged_at_warning(caplog, client):
    client.put("/tasks/42", json={"title": "x"})
    client.delete("/tasks/43")

    logs = app_logs(caplog)
    [update_entry] = find(logs, "Task not found for update")
    [delete_entry] = find(logs, "Task not found for delete")
    assert (update_entry["level"], update_entry["task_id"]) == ("WARNING", 42)
    assert (delete_entry["level"], delete_entry["task_id"]) == ("WARNING", 43)


def test_validation_failure_is_logged_at_warning(caplog, client):
    client.post("/tasks", json={"title": ""})

    [entry] = find(app_logs(caplog), "Request validation failed")
    assert entry["level"] == "WARNING"
    assert entry["errors"] == [{"loc": ["body", "title"], "type": "string_too_short"}]


def test_capacity_limit_is_logged_at_error(caplog, make_client):
    client = make_client(max_tasks=1)
    client.post("/tasks", json={"title": "Fills the store"})
    client.post("/tasks", json={"title": "Rejected"})

    [entry] = find(app_logs(caplog), "Task limit reached, task not created")
    assert entry["level"] == "ERROR"
    assert entry["max_tasks"] == 1


def test_unexpected_error_is_logged_at_error_with_traceback(caplog, make_client, monkeypatch):
    client = make_client(raise_server_exceptions=False)

    def broken_list_all():
        raise RuntimeError("simulated storage failure")

    monkeypatch.setattr(client.app.state.store, "list_all", broken_list_all)
    client.get("/tasks")

    [entry] = find(app_logs(caplog), "Unhandled error while processing request")
    assert entry["level"] == "ERROR"
    assert entry["route"] == "/tasks"
    assert "RuntimeError: simulated storage failure" in entry["exception"]


def test_startup_and_shutdown_are_logged(caplog):
    with TestClient(create_app(Settings(max_tasks=5, app_version="2.0.0"))):
        [started] = find(app_logs(caplog), "Application started")
        assert started["level"] == "INFO"
        assert (started["version"], started["max_tasks"]) == ("2.0.0", 5)

    assert len(find(app_logs(caplog), "Application stopped")) == 1


# --------------------------------------------------------------------------
# JSON format
# --------------------------------------------------------------------------


def test_all_application_logs_are_valid_json_with_required_fields(caplog, make_client):
    client = make_client(max_tasks=1)
    client.post("/tasks", json={"title": "ok"})  # INFO
    client.post("/tasks", json={"title": "full"})  # ERROR
    client.delete("/tasks/99")  # WARNING
    client.post("/tasks", json={})  # WARNING (validation)

    formatter = JsonFormatter()
    lines = [formatter.format(record) for record in caplog.records if record.name.startswith("app")]

    assert lines, "expected some log lines"
    for line in lines:
        assert "\n" not in line  # one log entry = one line
        entry = json.loads(line)  # raises if the line is not valid JSON
        assert {"timestamp", "level", "logger", "message"} <= entry.keys()
    assert {json.loads(line)["level"] for line in lines} >= {"INFO", "WARNING", "ERROR"}


def test_formatter_output_for_a_single_record():
    record = logging.LogRecord("app.example", logging.WARNING, __file__, 1, "Hello %s", ("world",), None)
    record.task_id = 7  # what logger.warning(..., extra={"task_id": 7}) does

    entry = json.loads(JsonFormatter().format(record))

    assert entry["level"] == "WARNING"
    assert entry["logger"] == "app.example"
    assert entry["message"] == "Hello world"
    assert entry["task_id"] == 7
    assert entry["timestamp"].endswith("+00:00")


def test_configure_logging_installs_a_single_json_handler():
    configure_logging("INFO")
    configure_logging("INFO")  # calling it again must not add a second handler

    json_handlers = [h for h in logging.getLogger().handlers if isinstance(h.formatter, JsonFormatter)]
    assert len(json_handlers) == 1


def test_log_level_also_applies_to_uvicorn_loggers():
    root_logger = logging.getLogger()
    original_level = root_logger.level
    # Simulate what uvicorn does at startup: give its logger its own level.
    logging.getLogger("uvicorn.error").setLevel(logging.INFO)
    try:
        configure_logging("WARNING")

        for name in ("app.main", "uvicorn", "uvicorn.error"):
            assert logging.getLogger(name).getEffectiveLevel() == logging.WARNING, name
    finally:
        root_logger.setLevel(original_level)  # keep other tests independent


# --------------------------------------------------------------------------
# No sensitive user data in logs
# --------------------------------------------------------------------------


def test_user_input_is_not_written_to_logs(caplog, client):
    # Valid request: title and description are stored but must not be logged.
    task = client.post("/tasks", json={"title": SENSITIVE_VALUE, "description": SENSITIVE_VALUE}).json()
    client.put(f"/tasks/{task['id']}", json={"title": SENSITIVE_VALUE})
    # Invalid requests: FastAPI's error details contain the submitted input.
    client.post("/tasks", json={"title": SENSITIVE_VALUE, "unknown": SENSITIVE_VALUE})
    client.post("/tasks", json={"title": SENSITIVE_VALUE * 20})

    formatter = JsonFormatter()
    all_output = "\n".join(formatter.format(record) for record in caplog.records)

    assert caplog.records, "expected some log records"
    assert SENSITIVE_VALUE not in all_output


def test_raw_url_paths_are_not_written_to_logs(caplog, client):
    # Text typed into the URL is user input, just like a request body.
    client.get(f"/{SENSITIVE_VALUE}")  # unknown route -> 404
    client.put(f"/tasks/{SENSITIVE_VALUE}", json={"title": "x"})  # invalid id -> 422
    client.delete("/tasks/12345")  # valid id, missing task -> 404

    logs = app_logs(caplog)
    all_output = "\n".join(json.dumps(entry) for entry in logs)
    assert SENSITIVE_VALUE not in all_output
    # Request logs identify the endpoint by its route template instead.
    routes = {entry["route"] for entry in find(logs, "Request completed")}
    assert routes == {"unmatched", "/tasks/{task_id}"}


def test_unknown_field_names_are_not_written_to_logs(caplog, client):
    # The *name* of an unknown field is chosen by the client, so it is user input too.
    client.post("/tasks", json={"title": "ok", SENSITIVE_VALUE: 1})

    [entry] = find(app_logs(caplog), "Request validation failed")
    assert SENSITIVE_VALUE not in json.dumps(entry)
    assert entry["errors"] == [{"loc": ["body", "<unknown>"], "type": "extra_forbidden"}]
