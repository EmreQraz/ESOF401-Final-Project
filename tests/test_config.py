"""Tests for reading settings from environment variables.

`monkeypatch.setenv` / `delenv` change environment variables only for the
duration of one test, so these tests do not affect each other or the machine.
"""

import pytest

from app.config import Settings

CONFIG_VARIABLES = ("APP_NAME", "APP_VERSION", "LOG_LEVEL", "MAX_TASKS")


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    """Start every test in this file without any of our variables set."""
    for name in CONFIG_VARIABLES:
        monkeypatch.delenv(name, raising=False)


def test_defaults_are_used_when_no_variables_are_set():
    assert Settings.from_env() == Settings(app_name="task-api", app_version="1.0.0", log_level="INFO", max_tasks=100)


def test_valid_variables_are_read(monkeypatch):
    monkeypatch.setenv("APP_NAME", "my-api")
    monkeypatch.setenv("APP_VERSION", "2.3.4")
    monkeypatch.setenv("LOG_LEVEL", "debug")  # case-insensitive
    monkeypatch.setenv("MAX_TASKS", "25")

    assert Settings.from_env() == Settings(app_name="my-api", app_version="2.3.4", log_level="DEBUG", max_tasks=25)


@pytest.mark.parametrize(
    ("name", "value", "expected_message"),
    [
        ("MAX_TASKS", "0", "MAX_TASKS must be at least 1"),
        ("MAX_TASKS", "-5", "MAX_TASKS must be at least 1"),
        ("MAX_TASKS", "abc", "MAX_TASKS must be an integer"),
        ("MAX_TASKS", "2.5", "MAX_TASKS must be an integer"),
        ("MAX_TASKS", "", "MAX_TASKS must be an integer"),
        ("LOG_LEVEL", "LOUD", "LOG_LEVEL must be one of"),
        ("LOG_LEVEL", "", "LOG_LEVEL must be one of"),
    ],
)
def test_invalid_variables_are_rejected(monkeypatch, name, value, expected_message):
    monkeypatch.setenv(name, value)

    with pytest.raises(ValueError, match=expected_message):
        Settings.from_env()


def test_settings_cannot_be_changed_after_creation():
    settings = Settings()

    with pytest.raises(AttributeError):
        settings.max_tasks = 5
