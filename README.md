# Task Management API ESOF401-Final-Project (From Code to Production)
Course: ESOF401 — Software Deployment and Maintenance (2026–27)

Instructor: Volkan Abur, PhD, PMP

Student: Yunus Emre Kiraz (20222022405)


A small REST API for managing tasks, built to demonstrate how an application is
packaged, deployed and observed with widely used free tools.

- **Application:** Python 3.13, FastAPI, structured JSON logging, Prometheus metrics
- **Packaging:** Docker and Docker Compose
- **CI/CD:** GitHub Actions (build → test → package), image published to GitHub Container Registry
- **Monitoring:** Prometheus (metrics and alert rules) and Grafana (dashboard)
- **Logs:** Grafana Alloy (collection) and Grafana Loki (storage and search)

The architecture diagram and the data flows are described in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Quick start: application + monitoring + logs

Requirements: Docker Engine with Docker Compose v2 (Docker Desktop on Windows/macOS).

```bash
cp .env.example .env          # Windows PowerShell: Copy-Item .env.example .env
# edit .env and set GRAFANA_ADMIN_PASSWORD
docker compose up -d --build
docker compose ps             # app shows "(healthy)" after a few seconds
```

| Service | URL | Notes |
|---|---|---|
| Task API | http://localhost:8000 | API docs at `/docs`, metrics at `/metrics` |
| Prometheus | http://localhost:9090 | Scrape target status at *Status → Targets*, alerts at *Alerts* |
| Grafana | http://localhost:3000/d/task-api | Log in with `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD` from `.env` |
| Logs | http://localhost:3000/explore | Grafana *Explore* with the *Loki* data source (Loki itself has no published port) |

All ports are published on `127.0.0.1` only (Alloy's log input `12201/udp` included). Stop the stack with
`docker compose stop` (keeps containers) or `docker compose down` (removes
containers, keeps the data volumes).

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

Requirements: Docker Engine (Docker Desktop on Windows/macOS). Stop the Compose
stack first (`docker compose stop`) or use another host port, because both use
port 8000.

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

These commands are for Bash (Linux, macOS, Git Bash on Windows). In Windows
PowerShell 5.1, `curl` is a different command and JSON quotes are removed from
arguments, so use for example:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/tasks -ContentType "application/json" -Body '{"title": "First task"}'
Invoke-RestMethod http://127.0.0.1:8000/tasks
```

The interactive documentation at http://127.0.0.1:8000/docs works in any browser.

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
configuration validation, the task limit under concurrent requests, the
`/metrics` output and the consistency of the monitoring configuration (every
metric used by the dashboard and the alert rules is exposed by the application,
the dashboard's data sources are provisioned, and the log tag set in
`docker-compose.yml` is the one Alloy keeps). Every test uses a fresh application with its own empty store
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

## Monitoring (Prometheus and Grafana)

`docker-compose.yml` starts five services: `app`, `prometheus`, `grafana`,
and for logs `loki` and `alloy` (see [Logs](#logs-loki-and-alloy)).

- **Prometheus** (`prom/prometheus:v3.17.0`) scrapes `http://app:8000/metrics`
  every 15 seconds (`monitoring/prometheus/prometheus.yml`). Inside the Compose
  network the application is reached by its service name `app`.
- **Alert rules** (`monitoring/prometheus/alert_rules.yml`):

  | Alert | Condition | Severity |
  |---|---|---|
  | `TaskApiDown` | Prometheus cannot scrape the application for 1 minute | critical |
  | `TaskApiHighServerErrorRate` | More than 5 % of requests return HTTP 5xx over 5 minutes, for 1 minute | warning |

- **Grafana** (`grafana/grafana:13.4.0`) is configured from files at startup
  (provisioning): the Prometheus and Loki data sources
  (`monitoring/grafana/provisioning/datasources/`) and the dashboard
  *Task Management API — Yunus Emre Kiraz*
  (`monitoring/grafana/dashboards/task-api-dashboard.json`) with four panels:

  | Panel | PromQL (simplified) |
  |---|---|
  | Request rate | `sum by (route) (rate(http_requests_total[…]))` |
  | HTTP errors (4xx and 5xx) | `sum(rate(http_requests_total{status_code=~"4.."}[…]))`, same for `5..` |
  | p95 response latency | `histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket[…])))` |
  | Stored tasks | `tasks_stored` |

- **Data** is kept in the named volumes `prometheus-data`, `grafana-data` and
  `loki-data`, so metrics history, Grafana settings and logs survive restarts
  and re-created containers.
- **Grafana password**: read from `.env` (ignored by Git). Grafana stores it on
  its first start; to change it later use Grafana's user settings.

## Logs (Loki and Alloy)

The application's JSON log lines are collected by **Grafana Alloy**
(`grafana/alloy:v1.23.0`), stored in **Grafana Loki** (`grafana/loki:3.7.11`)
and searched in Grafana (*Explore* → data source *Loki*).

```
app (stdout) ──Docker GELF logging driver, UDP 127.0.0.1:12201──▶ Alloy ──HTTP──▶ Loki ◀── Grafana
```

- **No Docker socket access.** The `gelf` logging driver is enabled only for
  the `app` service; the Docker engine itself sends the application's stdout
  lines to Alloy. Alloy runs as the unprivileged `alloy` user with all Linux
  capabilities dropped, has no host directories mounted, and keeps only
  messages tagged `task-api` (`monitoring/alloy/config.alloy`).
- **Labels** (kept few on purpose): `service_name="task-api"` and `level`
  (`INFO`, `WARNING`, `ERROR`, read from the JSON line). Other fields such as
  `route`, `status_code` or `task_id` are read at query time with `| json`.
- **Storage:** Loki keeps logs for 7 days in the `loki-data` volume
  (`monitoring/loki/loki-config.yml`). Loki has no published port; only
  Grafana and Alloy reach it inside the Compose network.
- **Trade-off:** GELF uses UDP, so log lines written while Alloy is not running
  are not stored in Loki. They are still available with
  `docker compose logs app`, because Docker keeps a local copy.
- On Linux, the logging driver reaches Alloy through the published port
  `127.0.0.1:12201/udp` in the same way as on Docker Desktop.

Example LogQL queries (Grafana → *Explore* → *Loki* → *Code*):

| Purpose | LogQL |
|---|---|
| All application logs | `{service_name="task-api"}` |
| Only errors | `{service_name="task-api", level="ERROR"}` |
| Only warnings | `{service_name="task-api", level="WARNING"}` |
| Only info | `{service_name="task-api", level="INFO"}` |
| Warnings and errors | `{service_name="task-api", level=~"WARNING\|ERROR"}` |
| Text search | `{service_name="task-api"} \|= "Task limit reached"` |
| Case-insensitive search | `{service_name="task-api"} \|~ "(?i)not found"` |
| JSON field filter | `{service_name="task-api"} \| json \| status_code >= 400` |
| Requests slower than 1 ms | `{service_name="task-api"} \| json \| message="Request completed" \| duration_ms > 1` |
| Log lines per level (graph) | `sum by (level) (count_over_time({service_name="task-api"}[1m]))` |

In the *Builder* mode the same filters are available as drop-downs: choose
the label `level` and the value `ERROR`, or add a *Line contains* filter.

## Generating traffic

`scripts/generate_traffic.py` sends realistic requests to the running API so
that the dashboard and the alerts have data. It uses only the Python standard
library (no `pip install` needed) and runs on Windows, Linux and macOS.

```bash
# Default: 3 minutes at 5 requests/second, overload phase from 60 s to 120 s
python scripts/generate_traffic.py

# Normal traffic only (no 503 errors), 2 minutes at 10 requests/second
python scripts/generate_traffic.py --duration 120 --rate 10 --overload-for 0

# Longer overload, repeatable request sequence
python scripts/generate_traffic.py --duration 300 --overload-at 30 --overload-for 180 --seed 42
```

On Linux/macOS use `python3` if `python` is not available.

| Option | Default | Meaning |
|---|---|---|
| `--base-url` | `http://127.0.0.1:8000` | API address |
| `--duration` | `180` | Total run time in seconds |
| `--rate` | `5` | Requests per second |
| `--overload-at` | `60` | Seconds after start when the overload phase begins |
| `--overload-for` | `60` | Length of the overload phase in seconds (`0` disables it) |
| `--seed` | random | Random seed for a repeatable request sequence |

What it sends:

- **Normal phase:** successful CRUD requests (200, 201, 204), requests for a
  task that does not exist (404) and invalid request bodies (422).
- **Overload phase:** the script creates tasks until `MAX_TASKS` is reached;
  new tasks are then rejected with **503**. When the phase ends, these extra
  tasks are deleted again.
- At the end (also after Ctrl+C) every task created by the script is deleted
  and a summary by HTTP status code is printed. The exit code is `1` if any
  response was not the expected one.

With the default settings about 30 % of the requests in the overload phase
return 503, so the `TaskApiHighServerErrorRate` alert becomes *pending* and
then *firing* in Prometheus (http://localhost:9090/alerts). It resolves a few
minutes after the overload ends. `TaskApiDown` can be seen by stopping the
application for more than a minute: `docker compose stop app`, then
`docker compose start app`.

The default address uses `127.0.0.1` rather than `localhost`: on Windows,
`localhost` is tried over IPv6 first, and because the ports are published on
IPv4 only, every request would be delayed by about 2 seconds.

## CI/CD pipeline

`.github/workflows/ci.yml` runs on every push and pull request to `main`, and
can also be started by hand from the *Actions* tab:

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
scripts/                Traffic generator (generate_traffic.py)
monitoring/prometheus/  Prometheus configuration and alert rules
monitoring/grafana/     Grafana provisioning (data sources, dashboard provider) and dashboard JSON
monitoring/loki/        Loki configuration
monitoring/alloy/       Alloy configuration (log collection pipeline)
docs/ARCHITECTURE.md    Architecture diagram, data flows, ports and configuration files
docs/diagrams/          Compact architecture diagram (SVG source, high-resolution PNG)
docs/CHECKLIST.md       Assignment compliance checklist with verification log
docs/LESSONS_LEARNED.md Problems met during the project and their solutions
.github/workflows/      CI/CD pipeline
Dockerfile              Container image definition
docker-compose.yml      Application + Prometheus + Grafana + Loki + Alloy
.env.example            Template for the local .env file (Grafana login, app settings)
```
