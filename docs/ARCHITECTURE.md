# Architecture

The diagram shows the application, the chosen tools and how **code**,
**metrics** and **logs** flow between them. Tracing (Jaeger/OpenTelemetry) is
not part of this project, so there is no trace flow.

| Phase | Tool |
|---|---|
| Packaging | Docker (Dockerfile) and Docker Compose |
| Deployment (CI/CD) | GitHub Actions, images published to GitHub Container Registry (GHCR) |
| Monitoring | Prometheus and Grafana |
| Logging (bonus) | Grafana Loki, with Grafana Alloy as the log collector |

A compact version of the same diagram for documents and printing is in
[`docs/diagrams/architecture.svg`](diagrams/architecture.svg) (source) and
[`docs/diagrams/architecture.png`](diagrams/architecture.png) (high resolution).

```mermaid
flowchart LR
    dev["Developer"]
    user["Browser, curl or<br/>scripts/generate_traffic.py"]

    subgraph github["GitHub"]
        repo["Repository<br/>EmreQraz/ESOF401-Final-Project"]
        subgraph actions["GitHub Actions: .github/workflows/ci.yml"]
            build["1. Build<br/>install, pip check,<br/>compile, import"]
            test["2. Test<br/>pytest"]
            package["3. Package<br/>docker build,<br/>smoke test"]
        end
        ghcr[("GHCR<br/>ghcr.io/emreqraz/esof401-final-project<br/>tags: latest, sha-commit")]
    end

    subgraph host["Local machine: docker compose up -d --build"]
        engine["Docker Engine<br/>gelf logging driver"]
        subgraph net["Compose network"]
            app["app<br/>FastAPI Task API<br/>/tasks, /health, /metrics"]
            prom["prometheus<br/>scrape + alert rules"]
            grafana["grafana<br/>dashboard + Explore"]
            alloy["alloy<br/>GELF receiver,<br/>keeps tag task-api"]
            loki["loki<br/>log storage<br/>no published port"]
        end
        promdata[("prometheus-data")]
        grafdata[("grafana-data")]
        lokidata[("loki-data")]
    end

    %% Code flow
    dev -->|"git push"| repo
    repo -->|"push or pull request to main"| build
    build --> test --> package
    package -->|"docker push, main branch only"| ghcr
    repo -.->|"git clone, then the Dockerfile<br/>is built locally by Compose"| app

    %% Requests
    user -->|"HTTP 127.0.0.1:8000"| app
    user -->|"HTTP 127.0.0.1:3000"| grafana
    user -->|"HTTP 127.0.0.1:9090"| prom

    %% Metrics flow
    app -->|"metrics: Prometheus pulls<br/>GET app:8000/metrics every 15 s"| prom
    prom -->|"PromQL"| grafana

    %% Logs flow
    app -->|"JSON log lines on stdout"| engine
    engine -->|"GELF over UDP<br/>127.0.0.1:12201"| alloy
    alloy -->|"HTTP push<br/>loki:3100/loki/api/v1/push"| loki
    loki -->|"LogQL"| grafana

    %% Persistent data
    prom --- promdata
    grafana --- grafdata
    loki --- lokidata
```

## Flows

### Code: from a commit to an image

1. A push or pull request to `main` starts `.github/workflows/ci.yml` on a
   GitHub-hosted runner (`ubuntu-24.04`).
2. **Build** installs the dependencies, runs `pip check`, compiles the code and
   imports the application. **Test** runs the automated tests with pytest.
   **Package** builds the Docker image from the `Dockerfile` and starts it as a
   smoke test: the container must become healthy, `/health` must answer and
   the process must not run as root.
3. Only for a push to `main` the image is pushed to GHCR with the tags
   `latest` and `sha-<short commit>`. The job logs in with the `GITHUB_TOKEN`
   that GitHub creates for each run; no secret is stored in the repository.
4. Locally, `docker compose up -d --build` builds the application image from the
   same `Dockerfile` (image `esof401-task-api:local`). The GHCR image can be run
   on its own with `docker run` (see the README); the Compose stack does not
   pull it.

### Metrics

1. The application counts every business request in
   `http_requests_total{method, route, status_code}`, measures its duration in
   `http_request_duration_seconds` and reports the number of stored tasks in
   `tasks_stored`. They are exposed at `/metrics`.
2. Prometheus pulls `http://app:8000/metrics` every 15 seconds
   (`monitoring/prometheus/prometheus.yml`) and stores the samples in the
   `prometheus-data` volume for 7 days.
3. Prometheus evaluates `monitoring/prometheus/alert_rules.yml` every 15 seconds
   (`TaskApiDown`, `TaskApiHighServerErrorRate`). Active alerts are shown on
   Prometheus' *Alerts* page; no Alertmanager or notification channel is
   configured.
4. Grafana queries Prometheus with PromQL for the four panels of the dashboard
   *Task Management API — Yunus Emre Kiraz*.

### Logs

1. The application writes one JSON object per line to stdout
   (`timestamp`, `level`, `logger`, `message` and context fields).
2. Docker's `gelf` logging driver is enabled only for the `app` service. It runs
   inside the Docker Engine, which sends each line as a GELF message over UDP to
   the port that Alloy publishes on `127.0.0.1:12201`. Docker also keeps a
   local copy, so `docker compose logs app` keeps working.
3. Alloy (`monitoring/alloy/config.alloy`) keeps only messages tagged
   `task-api`, stores the application's own JSON line, adds the labels
   `service_name="task-api"` and `level`, and pushes the lines to Loki over
   HTTP inside the Compose network.
4. Loki (`monitoring/loki/loki-config.yml`) stores the logs in the `loki-data`
   volume for 7 days. Grafana searches them with LogQL in *Explore*.

## Network and access

| Service | Image | Reachable from the host | Inside the Compose network | Data volume |
|---|---|---|---|---|
| `app` | built from `Dockerfile` (base `python:3.13.18-slim-trixie`) | `127.0.0.1:8000` | `app:8000` | – (tasks are kept in memory) |
| `prometheus` | `prom/prometheus:v3.17.0` | `127.0.0.1:9090` | `prometheus:9090` | `prometheus-data` |
| `grafana` | `grafana/grafana:13.4.0` | `127.0.0.1:3000` | `grafana:3000` | `grafana-data` |
| `loki` | `grafana/loki:3.7.11` | not published | `loki:3100` | `loki-data` |
| `alloy` | `grafana/alloy:v1.23.0` | `127.0.0.1:12201/udp` (log input only) | – | – |

- Every published port is bound to `127.0.0.1`, so no service is reachable from
  other machines on the network.
- No container mounts the Docker socket. Alloy receives logs from the Docker
  Engine instead of reading them through the socket, runs as the unprivileged
  user `alloy` with all Linux capabilities dropped and has only its
  configuration file mounted.
- The application container and Loki run as non-root users (uid 10001).
- The Grafana admin password is read from the local `.env` file, which is not
  committed.

## Configuration files

| File | Used by | Purpose |
|---|---|---|
| `Dockerfile` | Docker, CI, Compose | Application image |
| `docker-compose.yml` | Docker Compose | Starts the five services, ports, volumes, logging driver |
| `.github/workflows/ci.yml` | GitHub Actions | Build → test → package, push to GHCR |
| `monitoring/prometheus/prometheus.yml` | Prometheus | Scrape target and rule files |
| `monitoring/prometheus/alert_rules.yml` | Prometheus | Alert rules |
| `monitoring/grafana/provisioning/datasources/*.yml` | Grafana | Prometheus and Loki data sources |
| `monitoring/grafana/provisioning/dashboards/dashboards.yml` | Grafana | Loads the dashboard from a folder |
| `monitoring/grafana/dashboards/task-api-dashboard.json` | Grafana | The dashboard and its four panels |
| `monitoring/alloy/config.alloy` | Alloy | GELF input, filtering, labels, output to Loki |
| `monitoring/loki/loki-config.yml` | Loki | Storage, schema and retention |
