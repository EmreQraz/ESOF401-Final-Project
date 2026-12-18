"""HTTP endpoints.

There are two groups of endpoints:

* Business (CRUD) endpoints under /tasks - the actual features of the API.
  The assignment asks for 2-4 of these; this API has exactly 4.
* Operational endpoints (/health, /metrics) - not features for end
  users, but used by Docker, CI and monitoring tools to check and observe the
  running service.
"""

import logging
import time
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.models import Task, TaskInput
from app.storage import TaskLimitReachedError, TaskNotFoundError, TaskStore

logger = logging.getLogger(__name__)

task_router = APIRouter(prefix="/tasks", tags=["tasks"])
operations_router = APIRouter(tags=["operations"])

# Task ids start at 1, so 0 or negative ids are rejected with 422.
TaskId = Annotated[int, Path(gt=0)]


def get_store(request: Request) -> TaskStore:
    """Dependency that gives an endpoint the store created in create_app()."""
    return request.app.state.store


Store = Annotated[TaskStore, Depends(get_store)]


# --------------------------------------------------------------------------
# Business endpoints (CRUD)
# --------------------------------------------------------------------------


@task_router.post("", status_code=status.HTTP_201_CREATED)
def create_task(data: TaskInput, store: Store) -> Task:
    try:
        task = store.create(data)
    except TaskLimitReachedError as error:
        logger.error(
            "Task limit reached, task not created",
            extra={"max_tasks": error.max_tasks},
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error
    logger.info("Task created", extra={"task_id": task.id})
    return task


@task_router.get("")
def list_tasks(store: Store) -> list[Task]:
    return store.list_all()


@task_router.put("/{task_id}")
def update_task(task_id: TaskId, data: TaskInput, store: Store) -> Task:
    try:
        task = store.update(task_id, data)
    except TaskNotFoundError as error:
        logger.warning("Task not found for update", extra={"task_id": task_id})
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    logger.info("Task updated", extra={"task_id": task_id})
    return task


@task_router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: TaskId, store: Store) -> Response:
    try:
        store.delete(task_id)
    except TaskNotFoundError as error:
        logger.warning("Task not found for delete", extra={"task_id": task_id})
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    logger.info("Task deleted", extra={"task_id": task_id})
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --------------------------------------------------------------------------
# Operational endpoints
# --------------------------------------------------------------------------


@operations_router.get("/health")
def health(request: Request, store: Store) -> dict:
    """Report that the service is running, plus a few useful facts about it."""
    settings = request.app.state.settings
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "uptime_seconds": round(time.monotonic() - request.app.state.started_at, 1),
        "tasks_stored": store.count(),
        "max_tasks": store.max_tasks,
    }


@operations_router.get("/metrics", response_class=Response)
def metrics(request: Request) -> Response:
    """Expose all metrics in the Prometheus text format for scraping."""
    registry = request.app.state.metrics.registry
    return Response(content=generate_latest(registry), media_type=CONTENT_TYPE_LATEST)
