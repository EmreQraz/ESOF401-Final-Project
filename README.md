# Task Management API

A small REST API for managing tasks, built to demonstrate how an application is
packaged, deployed and observed with widely used free tools.

- **Application:** Python 3.13, FastAPI, structured JSON logging, Prometheus metrics
- **Packaging:** Docker
- **CI/CD:** GitHub Actions (build → test → package), image published to GitHub Container Registry

[![CI/CD](https://github.com/EmreQraz/ESOF401-Final-Project/actions/workflows/ci.yml/badge.svg)](https://github.com/EmreQraz/ESOF401-Final-Project/actions/workflows/ci.yml)

## Endpoints

| Type | Method | Path | Description | Success | Errors |
|---|---|---|---|---|---|
| Business | `POST` | `/tasks` | Create a task | 201 | 422 invalid body, 503 task limit reached |
| Business | `GET` | `/tasks` | List all tasks | 200 | – |
| Business | `PUT` | `/tasks/{task_id}` | Replace a task | 200 | 404 not found, 422 invalid id or body |
| Business | `DELETE` | `/tasks/{task_id}` | Delete a task | 204 | 404 not found, 422 invalid id |
| Operational | `GET` | `/health` | Service status, uptime and number of stored tasks | 200 | – |
| Operational | `GET` | `/metrics` | Metrics in Prometheus text format | 200 | – |

**Business** endpoints are the features of the API. **Operational** endpoints are
used by Docker, CI and monitoring tools; they are not written to the request log
and not counted in the request metrics.

Interactive API documentation is available at `/docs` while the service runs.

A task looks like this:

```json
{
  "id": 1,
  "title": "Write Dockerfile",
  "description": "Optional text, up to 1000 characters",
  "completed": false,
  "created_at": "2026-12-18T19:21:26.452678Z",
  "updated_at": "2026-12-18T19:21:26.452678Z"
}
```

`title` (1–200 characters) is required; unknown fields are rejected. `PUT`
replaces all editable fields, so omitted fields return to their defaults.

> Tasks are stored **in memory**. They are lost when the application or
> container restarts. This keeps the project focused on deployment and
> observability rather than on a database.

## Configuration

All settings are read from environment variables.

| Variable | Default | Description |
|---|---|---|
| `MAX_TASKS` | `100` | Maximum number of stored tasks. Further `POST` requests return 503 and log an ERROR. |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` or `CRITICAL` |
| `APP_NAME` | `task-api` | Service name shown by `/health` |
| `APP_VERSION` | `1.0.0` | Version shown by `/health` and `/docs` |

Invalid values (for example `MAX_TASKS=0`) stop the application at startup with
a clear error message.

## Run with Docker

Requirements: Docker Engine (Docker Desktop on Windows/macOS).

```bash
docker build -t task-api .
docker run -d --name task-api -p 127.0.0.1:8000:8000 -e MAX_TASKS=100 -e LOG_LEVEL=INFO task-api
```

Or run the image published by the pipeline:

```bash
docker run -d --name task-api -p 127.0.0.1:8000:8000 ghcr.io/emreqraz/esof401-final-project:latest
```

Check it:

```bash
docker ps                                  # STATUS shows "(healthy)" after a few seconds
curl http://127.0.0.1:8000/health
curl -X POST http://127.0.0.1:8000/tasks -H "Content-Type: application/json" -d '{"title": "First task"}'
curl http://127.0.0.1:8000/tasks
curl http://127.0.0.1:8000/metrics
docker logs task-api                       # one JSON object per line
docker stop task-api                       # graceful shutdown ("Application stopped" in the log)
```

The image is based on `python:3.13.18-slim-trixie`, contains only the runtime
dependencies, runs as the non-root user `app` (uid 10001) and defines a Docker
`HEALTHCHECK` that calls `/health`.

## Run locally without Docker

Requirements: Python 3.13.

```bash
python -m venv .venv
# Windows (PowerShell):  .venv\Scripts\Activate.ps1
# Linux/macOS:           source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --port 8000
```

## Automated tests

```bash
pip install -r requirements-dev.txt
python -m pytest -v
```

The test suite covers the CRUD endpoints, error responses (404, 422, 503, 500),
the health endpoint, JSON log output (levels, format, no user input in logs),
configuration validation, the task limit under concurrent requests and the
`/metrics` output. Every test uses a fresh application with its own empty store
and its own metrics registry, so tests are independent of each other. Warnings
are treated as errors (`pytest.ini`).

## Logging

Every log line is a single JSON object written to standard output, for example:

```json
{"timestamp": "2026-12-18T19:21:26.742+00:00", "level": "ERROR", "logger": "app.routes", "message": "Task limit reached, task not created", "max_tasks": 3}
```

| Level | When |
|---|---|
| INFO | Startup/shutdown, task created/updated/deleted, every request (`method`, `route`, `status_code`, `duration_ms`) |
| WARNING | Task not found (404), request validation failed (422) |
| ERROR | Task limit reached (503), unexpected error (500, with traceback) |

Request logs contain the route template (`/tasks/{task_id}`), not the raw URL,
and validation logs contain only the error location and type, never submitted
values or client-chosen field names.

## Metrics

| Metric | Type | Labels | Meaning |
|---|---|---|---|
| `http_requests_total` | Counter | `method`, `route`, `status_code` | Number of requests; successes and errors are told apart by `status_code` |
| `http_request_duration_seconds` | Histogram | `method`, `route` | Response time in seconds |
| `tasks_stored` | Gauge | – | Number of tasks currently stored |

Labels use route templates, so `/tasks/1` and `/tasks/2` are both counted as
`/tasks/{task_id}`; unknown paths are grouped as `unmatched` and non-standard
HTTP methods as `other`.

## CI/CD pipeline

`.github/workflows/ci.yml` runs on every push and pull request to `main`:

1. **Build** – install dependencies, `pip check`, compile and import the application
2. **Test** – run the automated tests
3. **Package** – build the Docker image, start it and wait for the health check
   (smoke test), then push it to GitHub Container Registry as
   `ghcr.io/emreqraz/esof401-final-project:latest` and `:sha-<commit>`
   (pushes to `main` only)

Publishing uses the token GitHub creates for each run; no secrets are stored in
the repository.

## Project structure

```
app/                    Application code
  main.py               Application factory, request logging/metrics, error handlers
  routes.py             Business and operational endpoints
  models.py             Request/response schemas
  storage.py            In-memory task store with the MAX_TASKS limit
  metrics.py            Prometheus metrics and label helpers
  logging_config.py     JSON log formatter
  config.py             Settings from environment variables
tests/                  Automated tests (pytest)
docs/CHECKLIST.md       Assignment compliance checklist with verification log
docs/LESSONS_LEARNED.md Problems met during the project and their solutions
.github/workflows/      CI/CD pipeline
Dockerfile              Container image definition
```
