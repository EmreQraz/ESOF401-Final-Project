"""Tests for the task CRUD endpoints and their error responses."""

import pytest


def create_task(client, **fields):
    """Create a task and return its JSON body; fails the test if creation fails."""
    payload = {"title": "Test task", **fields}
    response = client.post("/tasks", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


# --------------------------------------------------------------------------
# Successful CRUD operations
# --------------------------------------------------------------------------


def test_create_task_returns_201_and_stores_task(client):
    response = client.post("/tasks", json={"title": "Write tests", "description": "Stage 3"})

    assert response.status_code == 201
    task = response.json()
    assert task["id"] == 1
    assert task["title"] == "Write tests"
    assert task["description"] == "Stage 3"
    assert task["completed"] is False
    assert task["created_at"] == task["updated_at"]
    # Data state: the task is now in the store.
    assert client.get("/tasks").json() == [task]


def test_create_task_strips_surrounding_whitespace(client):
    task = create_task(client, title="  Padded title  ")

    assert task["title"] == "Padded title"


def test_list_tasks_is_empty_initially(client):
    response = client.get("/tasks")

    assert response.status_code == 200
    assert response.json() == []


def test_list_tasks_returns_all_tasks_in_creation_order(client):
    first = create_task(client, title="First")
    second = create_task(client, title="Second", completed=True)

    response = client.get("/tasks")

    assert response.status_code == 200
    assert response.json() == [first, second]


def test_update_task_replaces_fields_and_keeps_created_at(client):
    original = create_task(client, title="Old title", description="Old description", completed=True)

    response = client.put(f"/tasks/{original['id']}", json={"title": "New title"})

    assert response.status_code == 200
    updated = response.json()
    assert updated["id"] == original["id"]
    assert updated["title"] == "New title"
    # PUT replaces the whole task: omitted fields go back to their defaults.
    assert updated["description"] is None
    assert updated["completed"] is False
    assert updated["created_at"] == original["created_at"]
    assert updated["updated_at"] >= original["updated_at"]
    # Data state: the stored task is the updated one.
    assert client.get("/tasks").json() == [updated]


def test_delete_task_returns_204_and_removes_task(client):
    keep = create_task(client, title="Keep")
    remove = create_task(client, title="Remove")

    response = client.delete(f"/tasks/{remove['id']}")

    assert response.status_code == 204
    assert response.content == b""
    assert client.get("/tasks").json() == [keep]


def test_ids_are_not_reused_after_delete(client):
    first = create_task(client)
    client.delete(f"/tasks/{first['id']}")

    second = create_task(client)

    assert second["id"] == first["id"] + 1


# --------------------------------------------------------------------------
# 404 - task does not exist
# --------------------------------------------------------------------------


def test_update_missing_task_returns_404_and_changes_nothing(client):
    existing = create_task(client)

    response = client.put("/tasks/999", json={"title": "Ghost"})

    assert response.status_code == 404
    assert response.json() == {"detail": "Task 999 not found"}
    assert client.get("/tasks").json() == [existing]


def test_delete_missing_task_returns_404(client):
    response = client.delete("/tasks/999")

    assert response.status_code == 404
    assert response.json() == {"detail": "Task 999 not found"}


def test_deleting_the_same_task_twice_returns_404_the_second_time(client):
    task = create_task(client)

    assert client.delete(f"/tasks/{task['id']}").status_code == 204
    assert client.delete(f"/tasks/{task['id']}").status_code == 404


# --------------------------------------------------------------------------
# 422 - invalid input
# --------------------------------------------------------------------------


@pytest.mark.parametrize("bad_id", ["abc", "0", "-1", "1.5"])
@pytest.mark.parametrize("method", ["put", "delete"])
def test_invalid_task_id_returns_422(client, method, bad_id):
    existing = create_task(client)
    kwargs = {"json": {"title": "x"}} if method == "put" else {}

    response = getattr(client, method)(f"/tasks/{bad_id}", **kwargs)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", "task_id"]
    assert client.get("/tasks").json() == [existing]


@pytest.mark.parametrize(
    ("payload", "expected_error_type"),
    [
        ({"title": ""}, "string_too_short"),
        ({"title": "   "}, "string_too_short"),
        ({}, "missing"),
        ({"description": "no title"}, "missing"),
        ({"title": "x" * 201}, "string_too_long"),
        ({"title": "ok", "description": "x" * 1001}, "string_too_long"),
        ({"title": 123}, "string_type"),
        ({"title": "ok", "completed": "maybe"}, "bool_parsing"),
        ({"title": "ok", "priority": 5}, "extra_forbidden"),
    ],
    ids=[
        "empty-title",
        "whitespace-title",
        "empty-body",
        "missing-title",
        "title-too-long",
        "description-too-long",
        "title-not-string",
        "completed-not-bool",
        "unknown-field",
    ],
)
def test_invalid_body_on_create_returns_422_and_stores_nothing(client, payload, expected_error_type):
    response = client.post("/tasks", json=payload)

    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == expected_error_type
    assert client.get("/tasks").json() == []


def test_malformed_json_returns_422(client):
    response = client.post("/tasks", content=b'{"title": ', headers={"Content-Type": "application/json"})

    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "json_invalid"


def test_invalid_body_on_update_returns_422_and_keeps_task(client):
    existing = create_task(client, title="Unchanged")

    response = client.put(f"/tasks/{existing['id']}", json={"title": "", "priority": 1})

    assert response.status_code == 422
    assert client.get("/tasks").json() == [existing]


# --------------------------------------------------------------------------
# 503 - MAX_TASKS capacity limit
# --------------------------------------------------------------------------


def test_create_beyond_max_tasks_returns_503_and_stores_nothing(make_client):
    client = make_client(max_tasks=2)
    create_task(client, title="One")
    create_task(client, title="Two")

    response = client.post("/tasks", json={"title": "Three"})

    assert response.status_code == 503
    assert response.json() == {"detail": "Task limit of 2 reached"}
    assert [task["title"] for task in client.get("/tasks").json()] == ["One", "Two"]


def test_task_can_be_created_again_after_delete_frees_capacity(make_client):
    client = make_client(max_tasks=1)
    first = create_task(client, title="First")
    assert client.post("/tasks", json={"title": "Blocked"}).status_code == 503

    client.delete(f"/tasks/{first['id']}")
    response = client.post("/tasks", json={"title": "Second"})

    assert response.status_code == 201
    assert [task["title"] for task in client.get("/tasks").json()] == ["Second"]


def test_update_is_allowed_when_store_is_full(make_client):
    client = make_client(max_tasks=1)
    task = create_task(client)

    response = client.put(f"/tasks/{task['id']}", json={"title": "Still editable"})

    assert response.status_code == 200


# --------------------------------------------------------------------------
# 500 - unexpected error
# --------------------------------------------------------------------------


def test_unexpected_error_returns_generic_500(make_client, monkeypatch):
    # Simulate a bug inside the store, without adding any special endpoint to
    # the production code: the store method is replaced for this test only.
    client = make_client(raise_server_exceptions=False)

    def broken_list_all():
        raise RuntimeError("simulated storage failure")

    monkeypatch.setattr(client.app.state.store, "list_all", broken_list_all)

    response = client.get("/tasks")

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    # Internal details must not leak to the client.
    assert "simulated storage failure" not in response.text
