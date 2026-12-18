"""Application settings, read once from environment variables.

Keeping configuration in environment variables lets the same code and the
same Docker image run in different environments (local, CI, Compose) without
code changes, and keeps secrets out of the source code.
"""

import os
from dataclasses import dataclass

VALID_LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


@dataclass(frozen=True)
class Settings:
    """Immutable settings object shared by the whole application."""

    app_name: str = "task-api"
    app_version: str = "1.0.0"
    log_level: str = "INFO"
    # Upper limit for stored tasks. The store lives in memory, so the limit
    # protects the process from unbounded memory growth.
    max_tasks: int = 100

    @classmethod
    def from_env(cls) -> "Settings":
        """Build settings from environment variables, falling back to defaults."""
        log_level = os.getenv("LOG_LEVEL", cls.log_level).upper()
        if log_level not in VALID_LOG_LEVELS:
            raise ValueError(f"LOG_LEVEL must be one of {VALID_LOG_LEVELS}, got {log_level!r}")

        return cls(
            app_name=os.getenv("APP_NAME", cls.app_name),
            app_version=os.getenv("APP_VERSION", cls.app_version),
            log_level=log_level,
            max_tasks=_read_positive_int("MAX_TASKS", cls.max_tasks),
        )


def _read_positive_int(name: str, default: int) -> int:
    """Read an environment variable that must be a whole number >= 1."""
    raw_value = os.getenv(name, str(default))
    try:
        value = int(raw_value)
    except ValueError:
        raise ValueError(f"{name} must be an integer, got {raw_value!r}") from None
    if value < 1:
        raise ValueError(f"{name} must be at least 1, got {value}")
    return value
