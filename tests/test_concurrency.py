"""The MAX_TASKS limit must hold when many requests arrive at the same time.

Without the lock in TaskStore, two threads could both see "4 of 5 tasks
stored", both pass the limit check, and store 6 tasks.
"""

import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.models import TaskInput
from app.storage import TaskLimitReachedError, TaskStore

MAX_TASKS = 5
ATTEMPTS = 50


@pytest.fixture
def frequent_thread_switching():
    """Make Python switch between threads as often as possible.

    This raises the chance that threads interleave inside the store, which
    makes a missing lock far more likely to show up as a failure.
    """
    original = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    yield
    sys.setswitchinterval(original)


def test_store_limit_holds_under_concurrent_creates(frequent_thread_switching):
    store = TaskStore(max_tasks=MAX_TASKS)
    start_together = threading.Barrier(ATTEMPTS)

    def attempt(i: int) -> bool:
        start_together.wait()  # release all threads at the same moment
        try:
            store.create(TaskInput(title=f"Task {i}"))
            return True
        except TaskLimitReachedError:
            return False

    with ThreadPoolExecutor(max_workers=ATTEMPTS) as pool:
        results = list(pool.map(attempt, range(ATTEMPTS)))

    assert results.count(True) == MAX_TASKS
    assert store.count() == MAX_TASKS
    ids = [task.id for task in store.list_all()]
    assert sorted(ids) == list(range(1, MAX_TASKS + 1))  # unique, no gaps


def test_api_limit_holds_under_concurrent_requests(make_client, frequent_thread_switching):
    client = make_client(max_tasks=MAX_TASKS)

    def post(i: int) -> int:
        return client.post("/tasks", json={"title": f"Task {i}"}).status_code

    with ThreadPoolExecutor(max_workers=20) as pool:
        status_codes = list(pool.map(post, range(ATTEMPTS)))

    assert status_codes.count(201) == MAX_TASKS
    assert status_codes.count(503) == ATTEMPTS - MAX_TASKS
    tasks = client.get("/tasks").json()
    assert len(tasks) == MAX_TASKS
    assert len({task["id"] for task in tasks}) == MAX_TASKS
