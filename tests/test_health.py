"""Tests for the operational /health endpoint."""


def test_health_reports_ok_and_initial_state(make_client):
    client = make_client(app_name="task-api-test", app_version="9.9.9", max_tasks=7)

    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "task-api-test"
    assert body["version"] == "9.9.9"
    assert body["tasks_stored"] == 0
    assert body["max_tasks"] == 7
    assert body["uptime_seconds"] >= 0


def test_health_reflects_number_of_stored_tasks(client):
    client.post("/tasks", json={"title": "First"})
    client.post("/tasks", json={"title": "Second"})

    assert client.get("/health").json()["tasks_stored"] == 2


def test_each_test_starts_with_an_empty_store(client):
    # Other tests in this file create tasks; a fresh fixture must not see them.
    assert client.get("/tasks").json() == []
    assert client.get("/health").json()["tasks_stored"] == 0


def test_two_apps_do_not_share_data(make_client):
    first = make_client()
    second = make_client()

    first.post("/tasks", json={"title": "Only in the first app"})

    assert len(first.get("/tasks").json()) == 1
    assert second.get("/tasks").json() == []
