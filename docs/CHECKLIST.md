# Assignment Compliance Checklist

Source of truth: the ESOF401 final assignment brief (*From Code to Production: Package, Deploy and Observe a Small Application*).
An item is marked ✅ **only after it has been verified**, with a note on how it was verified.

Legend: ⬜ not started · 🟡 in progress · ✅ verified

## Chosen tools

| Phase | Tool | Role |
|---|---|---|
| Packaging | Docker Engine + Docker Compose | Required tool 1 |
| Deployment (CI/CD) | GitHub Actions | Required tool 2 |
| Monitoring | Prometheus + Grafana (count as one tool) | Required tool 3 |
| Logging | Grafana Loki + Grafana Alloy | Optional bonus tool (after tools 1–3 are verified) |

## 1. Application (10 pts)

| # | Requirement | Evidence / file | Status |
|---|---|---|---|
| 1.1 | Web API with 2–4 endpoints (task CRUD: `POST /tasks`, `GET /tasks`, `PUT /tasks/{id}`, `DELETE /tasks/{id}`) | `app/routes.py`, `tests/test_tasks.py` | ✅ |
| 1.2 | Health endpoint `/health` | `app/routes.py`, `tests/test_health.py` | ✅ |
| 1.3 | Structured JSON logs at INFO, WARNING and ERROR level | `app/logging_config.py`, `tests/test_logging.py` | ✅ |
| 1.4 | Controlled ERROR path: `MAX_TASKS` limit returns 503 and logs ERROR | `app/storage.py`, `tests/test_tasks.py`, `tests/test_concurrency.py` | ✅ |
| 1.5 | At least one automated test, runnable in the pipeline | `tests/` (62 tests), Test job of `.github/workflows/ci.yml` | ✅ |
| 1.6 | Public GitHub repository `ESOF401-Final-Project` | https://github.com/EmreQraz/ESOF401-Final-Project | ✅ |
| 1.7 | Clear `README.md` explaining how to run everything | `README.md` (application, Docker, Compose stack, monitoring, traffic generator, tests, CI/CD); clean-clone run still to be done | 🟡 |

## 2. Packaging – Docker (15 pts)

| # | Requirement | Evidence / file | Status |
|---|---|---|---|
| 2.1 | `Dockerfile` for the application (pinned slim base, runtime dependencies only, non-root user, HEALTHCHECK, exec-form CMD, single worker) | `Dockerfile`, `.dockerignore` | ✅ |
| 2.2 | `docker-compose.yml` starts the application **and** the other tools together | `docker-compose.yml` (app, prometheus, grafana, loki, alloy) | ✅ |
| 2.3 | Docker images pinned to specific versions | `python:3.13.18-slim-trixie`, `prom/prometheus:v3.17.0`, `grafana/grafana:13.4.0`, `grafana/loki:3.7.11`, `grafana/alloy:v1.23.0` | ✅ |

## 3. Deployment – GitHub Actions (15 pts)

| # | Requirement | Evidence / file | Status |
|---|---|---|---|
| 3.1 | Workflow with stages build → test → package (image build) | `.github/workflows/ci.yml` (jobs Build → Test → Package) | ✅ |
| 3.2 | (Plus) Push image to GitHub Container Registry | `ghcr.io/emreqraz/esof401-final-project` (`latest`, `sha-<commit>`) | ✅ |
| 3.3 | At least one successful pipeline run | Runs 50379945402, 50383655560 and 50387085840 succeeded; screenshot for the report still to be taken | 🟡 |

## 4. Monitoring – Prometheus + Grafana (15 pts)

| # | Requirement | Evidence / file | Status |
|---|---|---|---|
| 4.1 | `/metrics` endpoint exposed by the application | `app/metrics.py`, `app/routes.py`, `tests/test_metrics.py` | ✅ |
| 4.2 | `prometheus.yml` scrapes the application | `monitoring/prometheus/prometheus.yml`, target `app:8000` = up | ✅ |
| 4.3 | Grafana dashboard with at least 2 panels | `monitoring/grafana/dashboards/task-api-dashboard.json` (4 panels, provisioned) | ✅ |
| 4.4 | (Plus) Alert rule | `monitoring/prometheus/alert_rules.yml` (`TaskApiDown`, `TaskApiHighServerErrorRate`; both seen firing); alert screenshot taken | ✅ |
| 4.5 | Name "Yunus Emre Kiraz" visible in the dashboard | Dashboard title "Task Management API — Yunus Emre Kiraz"; screenshot taken | ✅ |

## 5. Logging – Loki + Alloy (bonus, up to 5 pts)

| # | Requirement | Evidence / file | Status |
|---|---|---|---|
| 5.1 | Application logs shipped to Loki | `monitoring/loki/loki-config.yml`, `monitoring/alloy/config.alloy` (Docker GELF driver → Alloy → Loki, no Docker socket) | ✅ |
| 5.2 | A log search shown in Grafana | Text search verified through Grafana's Loki data source; Explore screenshot taken | ✅ |
| 5.3 | A filter by log level shown in Grafana | `level` label (INFO, WARNING, ERROR) verified; ERROR filter screenshot taken | ✅ |

## 6. End-to-end demonstration (15 pts)

| # | Requirement | Evidence / file | Status |
|---|---|---|---|
| 6.1 | Traffic generator (normal requests and some errors) | `scripts/generate_traffic.py` (standard library only; 200/201/204, 404, 422, controlled 503) | ✅ |
| 6.2 | Metrics appear on the dashboard after traffic | Main stack: all 4 panel queries returned data through Grafana's API after real traffic; dashboard screenshot taken | ✅ |
| 6.3 | Error logs visible (Loki if bonus is done) | `{service_name="task-api", level="ERROR"}` returned all 76 error lines; screenshot taken | ✅ |

## 7. Documentation (15 + 5 pts)

| # | Requirement | Evidence / file | Status |
|---|---|---|---|
| 7.1 | One architecture diagram (app, tools, code/metrics/logs flow) | `docs/ARCHITECTURE.md`, report | ⬜ |
| 7.2 | Explanation of key configuration lines for each tool | Report | ⬜ |
| 7.3 | "Why these tools": 2–3 sentences per phase vs. an alternative | Report | ⬜ |
| 7.4 | Problems and lessons learned | `docs/LESSONS_LEARNED.md`, report | 🟡 |
| 7.5 | Statement of AI assistance used | Report | ⬜ |

## 8. Submission and reproducibility (10 pts)

| # | Requirement | Evidence / file | Status |
|---|---|---|---|
| 8.1 | No passwords, tokens or keys committed | `.gitignore`, `.env.example`, repository review | ⬜ |
| 8.2 | Assignment PDF and Word report excluded from the repository | `.gitignore`, `.dockerignore` | ✅ |
| 8.3 | System starts from a clean clone by following the README | Clean-clone test | ⬜ |
| 8.4 | Word report, 10–15 pages, named `Name_Surname_StudentID_ESOF401_Final.docx`, name and ID on cover | Report (not in repository) | ⬜ |
| 8.5 | Repository is public | GitHub (anonymous HTTP 200) | ✅ |
| 8.6 | Real screenshots of pipeline, dashboard and logs | Taken: Grafana dashboard, Prometheus targets, alerts, Swagger UI, Loki logs (ERROR filter, text search, all levels); pending: pipeline | 🟡 |

## Verification log

| Date | Item | How it was verified |
|---|---|---|
| 2026-12-18 | 8.2 | `git check-ignore` confirms `ESOF401_Final_Assignment_Deploy_and_Observe.pdf`, `ozetle.pdf` and `*.docx` are ignored; a throwaway Docker build showed that neither PDF is in the build context. |
| 2026-12-18 | Environment | Fresh virtual environment installed from `requirements-dev.txt`; `pip check` reported no broken requirements. |
| 2026-12-18 | 1.1, 1.2, 1.4 | Manual check against a running uvicorn server (`MAX_TASKS=3`) with curl: 201/200/204 for valid CRUD calls, 404 for missing ids, 422 for invalid bodies and ids, 503 when the limit is reached; `/health` returns 200. Automated tests pending (Stage 3). |
| 2026-12-18 | 1.3 | 36 log lines from that run parsed as valid JSON; INFO, WARNING (404, 422) and ERROR (limit reached) all present. Automated tests pending (Stage 3). |
| 2026-12-18 | 1.1–1.4, 1.5 | `pytest`: 61 tests pass (5 files: CRUD, 404, 422, 503, re-create after delete, 500 via monkeypatch, log levels, JSON format, no user input in logs, invalid environment variables, concurrency). Full suite run 3 times, once in reverse order and each file alone: all passed. Mutation checks on a throwaway copy (lock removed, user input logged, limit check removed) made the relevant tests fail, so the tests do detect these bugs. |
| 2026-12-18 | 2.1 | Image `esof401-task-api` built from `python:3.13.18-slim-trixie` (Python 3.13.18, Debian 13), 202 MB (base 178 MB + ~20 MB dependencies). Container reached `healthy` in 3 s; the same 18 HTTP checks as Stage 2 gave the expected 200/201/204/404/422/503 codes; all `docker logs` lines are valid JSON; process runs as `uid=10001(app)` and cannot write to `/app`; `docker stop` took 0.7 s with exit code 0 and logged "Application stopped"; after `docker start` the task list was empty; `LOG_LEVEL=WARNING` hides all INFO lines; `MAX_TASKS=0` stops the container with exit code 1. The image contains only `app/*.py` and `requirements.txt` in `/app`, no PDF/DOCX/.env files, no pytest/httpx2, and no 8+ digit numbers. Unit tests: 62 passed (2 runs). |
| 2026-12-18 | 1.6, 8.5 | First push `git push -u origin main` (no force): remote `main` = local `main` (then `d3946ce`). Anonymous request to the repository page returned HTTP 200; the assignment PDF URL on `main` returned HTTP 404. |
| 2026-12-18 | Repository history | Automatically added `Co-Authored-By` trailers removed from the first three commit messages (before any CI run or package existed). Old → new: `45732ab` → `30a0e9d`, `419b4f2` → `9ea1f23`, `d3946ce` → `85be6ec`. Trees, author/committer names, e-mails and dates verified identical; 62 tests passed; pushed with `--force-with-lease` pinned to `d3946ce`; remote `main` = local `main` = `85be6ec`. |
| 2026-12-18 | 1.5, 3.1, 3.2 | Pipeline run 50379945402 (push of `b451cce`, runner `ubuntu-24.04`): Build 15 s, Test 12 s, Package 31 s, every step `success`. The Test job runs `pytest -v`, which fails when tests fail or none are collected. The Package job built the image, passed the smoke test (healthy, `/health` 200, non-root) and pushed `ghcr.io/emreqraz/esof401-final-project:latest` and `:sha-b451cce`. Both tags pulled without credentials (package is public), point to the same image, carry the `org.opencontainers.image.source`/`revision` labels, and the container became healthy locally (HTTP 200/201, uid 10001). |
| 2026-12-18 | 4.1 | `/metrics` exposes `http_requests_total` (method, route, status_code), `http_request_duration_seconds` (histogram) and `tasks_stored` (gauge) from a separate registry per app. Tests: 81 passed, twice (17 new metric tests, 2 new log-leak tests). Mutation checks on throwaway copies: double counting, counting `/health`/`/metrics`, raw URL as label, a shared global registry and skipping requests that raise were each caught by failing tests. Real HTTP against uvicorn (`MAX_TASKS=2`): 12 requests produced exactly 12 counted samples with the right route templates and status codes (201, 200, 204, 404, 422, 503, 405); 5 `/health` calls were not counted; no raw ids or user input in `/metrics` or in the logs. Same checks in the Docker image `esof401-task-api:stage7`. |
| 2026-12-18 | 2.2, 2.3, 4.2–4.5, 6.2 | `promtool check config` / `check rules`: valid, 2 rules. Stack started as a separate Compose project `esof401-verify` (temporary random Grafana password, `MAX_TASKS=5`): app healthy, ports bound to 127.0.0.1 only, Prometheus 3.17.0 target `http://app:8000/metrics` up, both rules loaded; Grafana 13.4.0 data source health OK, dashboard `task-api` provisioned with the exact title and 4 panels, anonymous API access 401. 95 s of traffic (1239 requests: 200×690, 201×5, 404×117, 422×86, 503×341): every panel query returned data through Grafana; `TaskApiHighServerErrorRate` fired at 27.87 % 5xx; stopping the app made `up` 0 and `TaskApiDown` fired; both alerts cleared after the app was back. After re-creating the Prometheus and Grafana containers, metric history (503 counter max 341) and a Grafana dashboard star were still present. Grafana startup log: 0 errors after the mount fix. |
| 2026-12-18 | Stage 8 publication | Commit `57778b3` pushed normally; pipeline run 50387085840: Build 10/10, Test 8/8, Package 10/10 steps succeeded; `ghcr.io/emreqraz/esof401-final-project:latest` revision label = `57778b35b6bd…`. |
| 2026-12-19 | 6.1, 6.2, 4.4 | `scripts/generate_traffic.py`: compiles, imports only standard-library modules, ASCII-only output; `--rate 0` rejected (exit 2); API not running reported (exit 1). Main stack (`docker compose up -d --build` with the user's `.env`, `MAX_TASKS=100`): default run with `--seed 42` = 1089 requests in 180 s (200×432, 201×189, 204×189, 404×86, 422×91, 503×102), 0 unexpected, exit 0. Prometheus totals after two runs (1319 requests) matched the sum of both script summaries for every status code. `tasks_stored` went 0 → 100 during overload → 0 after cleanup. `TaskApiHighServerErrorRate`: pending at 5xx ratio 12.4 %, firing about 45 s later. All 4 dashboard panel queries returned data through Grafana's API. Linux check in `python:3.13.18-slim-trixie` on the Compose network: 431 requests, 0 unexpected, exit 0; SIGINT during the overload phase still deleted all created tasks (`tasks_stored` = 0). |
| 2026-12-19 | 4.4, 4.5, 6.2, 8.6 | Reported by the project owner: screenshots taken of the Grafana dashboard, Prometheus targets page, Swagger UI (`/docs`) and Prometheus alerts; `TaskApiDown` checked by hand through the pending, firing and inactive states. |
| 2026-12-19 | Stage 9 publication | Commit `00425ea` pushed normally; pipeline run 50395661267: Build 10/10, Test 8/8, Package 10/10 steps succeeded; GHCR `latest` revision = `00425eaf654e…`. |
| 2026-12-19 | 2.2, 2.3, 5.1–5.3, 6.3 | `loki -verify-config` and `alloy validate` passed; `config.alloy` matches `alloy fmt`. Stack updated with `docker compose up -d --build` (existing volumes and Prometheus history kept: max total 2059 before and after). Alloy runs as uid 473 with all capabilities dropped and only its config file mounted; Loki runs as uid 10001 without a published port; no container mounts `docker.sock`; host listens only on 127.0.0.1 (8000, 9090, 3000, 12201/udp). Traffic run (`--seed 10`): 1088 requests (200×442, 201×187, 204×187, 404×102, 422×94, 503×76), 0 unexpected. Loki counts matched the expected numbers exactly: ERROR 76 (= 503), WARNING 196 (= 404 + 422), INFO 1669 (5 startup + 1088 request logs + 187 created + 202 updated + 187 deleted). Alloy metrics: 1943 GELF messages received, 1941 sent to Loki, 2 dropped as `not_task_api` (two test messages with another tag), 0 parsing errors, 0 write drops. Every README LogQL example returned results. After re-creating the Loki container the stored logs were still there and new logs kept arriving (51 requests → 51 request logs). Grafana: Prometheus and Loki data sources healthy, dashboard unchanged. 91 tests passed twice (10 new monitoring configuration tests; each of 4 deliberate config breakages in a temporary copy made exactly one test fail). |
| 2026-12-19 | 5.2, 5.3, 6.3, 8.6 | Reported by the project owner: in Grafana Explore (Loki) the ERROR level filter, a text search and all three log levels together were checked by hand, and a screenshot of each was taken. |
