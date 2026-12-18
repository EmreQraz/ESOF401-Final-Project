"""Shared pytest fixtures.

Every test gets a brand-new application with its own empty in-memory store,
built from explicit Settings (not from environment variables). Tests therefore
never share data and give the same result in any order and on any machine.
"""

from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

ClientFactory = Callable[..., TestClient]


@pytest.fixture
def make_client() -> Iterator[ClientFactory]:
    """Factory fixture: make_client(max_tasks=3) returns a client for a fresh app.

    Using the client as a context manager runs the app's startup and shutdown
    code (lifespan), just like a real server does.
    """
    open_clients: list[TestClient] = []

    def factory(raise_server_exceptions: bool = True, **settings_overrides) -> TestClient:
        app = create_app(Settings(**settings_overrides))
        client = TestClient(app, raise_server_exceptions=raise_server_exceptions)
        client.__enter__()
        open_clients.append(client)
        return client

    yield factory

    for client in open_clients:
        client.__exit__(None, None, None)


@pytest.fixture
def client(make_client: ClientFactory) -> TestClient:
    """A client for a fresh app with default settings (MAX_TASKS=100)."""
    return make_client()
