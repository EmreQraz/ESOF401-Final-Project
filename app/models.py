"""Data models (schemas) for tasks.

Pydantic validates every incoming request body against these models.
Invalid input is rejected automatically with HTTP 422 before our code runs.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TaskInput(BaseModel):
    """Fields a client sends when creating (POST) or replacing (PUT) a task."""

    # Strip surrounding spaces, so a title of only spaces becomes empty and
    # fails the min_length check. Unknown fields are rejected, not ignored.
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    completed: bool = False


class Task(TaskInput):
    """A stored task, as returned by the API."""

    id: int
    created_at: datetime
    updated_at: datetime
