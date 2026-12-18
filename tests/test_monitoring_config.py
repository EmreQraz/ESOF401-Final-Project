"""Consistency checks between the monitoring configuration and the application.

If a metric is renamed in the code, the dashboard and the alert rules would
silently show no data; these tests fail instead. Only the standard library is
used, so no YAML parser is needed: the few values checked are read as text.
"""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DASHBOARD = ROOT / "monitoring" / "grafana" / "dashboards" / "task-api-dashboard.json"
ALERT_RULES = ROOT / "monitoring" / "prometheus" / "alert_rules.yml"
DATASOURCES = ROOT / "monitoring" / "grafana" / "provisioning" / "datasources"
COMPOSE = ROOT / "docker-compose.yml"
ALLOY = ROOT / "monitoring" / "alloy" / "config.alloy"

# PromQL words in our queries that are functions or keywords, not metric names.
PROMQL_WORDS = {"sum", "rate", "histogram_quantile", "or", "vector", "by"}
# Series created by Prometheus itself, not by the application.
PROMETHEUS_SERIES = {"up"}


def dashboard_queries() -> list[str]:
    dashboard = json.loads(DASHBOARD.read_text(encoding="utf-8"))
    return [target["expr"] for panel in dashboard["panels"] for target in panel["targets"]]


def alert_rule_queries() -> list[str]:
    """Return every "expr:" value, including multi-line "expr: |" blocks."""
    queries, lines = [], ALERT_RULES.read_text(encoding="utf-8").splitlines()
    for index, line in enumerate(lines):
        match = re.match(r"^(\s*)expr:\s*(.*)$", line)
        if not match:
            continue
        indent, value = len(match.group(1)), match.group(2).strip()
        if value not in ("|", ">"):
            queries.append(value)
            continue
        block = []
        for next_line in lines[index + 1:]:
            if next_line.strip() and len(next_line) - len(next_line.lstrip()) <= indent:
                break
            block.append(next_line.strip())
        queries.append(" ".join(block))
    return queries


def metric_names(query: str) -> set[str]:
    """Metric names used in a PromQL query."""
    query = re.sub(r'"[^"]*"', "", query)        # string values
    query = re.sub(r"\{[^}]*\}", "", query)      # label matchers
    query = re.sub(r"\[[^\]]*\]", "", query)     # range selectors
    query = re.sub(r"\bby\s*\([^)]*\)", "", query)  # grouping labels
    names = set(re.findall(r"[a-zA-Z_:][a-zA-Z0-9_:]*", query))
    return names - PROMQL_WORDS


def exposed_sample_names(client) -> set[str]:
    client.post("/tasks", json={"title": "Creates the histogram series"})
    text = client.get("/metrics").text
    return {re.split(r"[{ ]", line, maxsplit=1)[0] for line in text.splitlines() if line and not line.startswith("#")}


def test_queries_were_found():
    assert len(dashboard_queries()) == 5
    assert len(alert_rule_queries()) == 2


@pytest.mark.parametrize("query", dashboard_queries() + alert_rule_queries())
def test_every_metric_in_dashboard_and_alert_rules_is_exposed_by_the_app(client, query):
    names = metric_names(query)
    exposed = exposed_sample_names(client)

    assert names, f"no metric name found in: {query}"
    missing = names - PROMETHEUS_SERIES - exposed
    assert not missing, f"not exposed by /metrics: {sorted(missing)}"


def test_dashboard_data_sources_are_provisioned():
    provisioned = set(re.findall(r"^\s*uid:\s*(\S+)\s*$", "".join(
        path.read_text(encoding="utf-8") for path in sorted(DATASOURCES.glob("*.yml"))), re.MULTILINE))
    dashboard = json.loads(DASHBOARD.read_text(encoding="utf-8"))
    used = {panel["datasource"]["uid"] for panel in dashboard["panels"]}

    assert {"prometheus", "loki"} <= provisioned
    assert used <= provisioned


def test_alloy_keeps_exactly_the_tag_that_compose_gives_the_app_logs():
    compose_tags = re.findall(r"^\s*tag:\s*(\S+)\s*$", COMPOSE.read_text(encoding="utf-8"), re.MULTILINE)
    alloy_filter = re.findall(r'selector\s*=\s*"\{tag!=\\"([^"\\]+)\\"\}"', ALLOY.read_text(encoding="utf-8"))

    assert compose_tags == ["task-api"]
    assert alloy_filter == ["task-api"]
