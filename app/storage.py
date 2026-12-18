"""In-memory task store.

Data is kept in a Python dictionary, so it is lost when the process restarts.
This is a deliberate simplification: the assignment is about deployment and
observability, not persistence. All data access goes through this class, so it
could later be replaced by a database without changing the HTTP layer.
"""

import threading
from datetime import UTC, datetime

from app.models import Task, TaskInput


class TaskNotFoundError(Exception):
    """Raised when a task id does not exist."""

    def __init__(self, task_id: int) -> None:
        super().__init__(f"Task {task_id} not found")
        self.task_id = task_id


class TaskLimitReachedError(Exception):
    """Raised when creating a task would exceed the configured MAX_TASKS."""

    def __init__(self, max_tasks: int) -> None:
        super().__init__(f"Task limit of {max_tasks} reached")
        self.max_tasks = max_tasks


class TaskStore:
    """Thread-safe in-memory storage for tasks."""

    def __init__(self, max_tasks: int) -> None:
        self.max_tasks = max_tasks
        self._tasks: dict[int, Task] = {}
        self._next_id = 1
        # FastAPI runs normal (non-async) endpoints in a thread pool, so two
        # requests can touch the store at the same time. The lock makes each
        # operation atomic.
        self._lock = threading.Lock()

    def count(self) -> int:
        with self._lock:
            return len(self._tasks)

    def list_all(self) -> list[Task]:
        with self._lock:
            return list(self._tasks.values())

    def create(self, data: TaskInput) -> Task:
        with self._lock:
            if len(self._tasks) >= self.max_tasks:
                raise TaskLimitReachedError(self.max_tasks)
            now = datetime.now(UTC)
            task = Task(id=self._next_id, created_at=now, updated_at=now, **data.model_dump())
            self._tasks[task.id] = task
            self._next_id += 1
            return task

    def update(self, task_id: int, data: TaskInput) -> Task:
        """Replace all editable fields of a task (PUT semantics)."""
        with self._lock:
            existing = self._tasks.get(task_id)
            if existing is None:
                raise TaskNotFoundError(task_id)
            task = Task(
                id=task_id,
                created_at=existing.created_at,
                updated_at=datetime.now(UTC),
                **data.model_dump(),
            )
            self._tasks[task_id] = task
            return task

    def delete(self, task_id: int) -> None:
        with self._lock:
            if self._tasks.pop(task_id, None) is None:
                raise TaskNotFoundError(task_id)
