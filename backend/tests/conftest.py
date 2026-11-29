"""Fixtures for the API tests. Needs a built warehouse: run `uv run poe refresh` (or `poe generate` + `poe build`)."""

import duckdb
import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import app


@pytest.fixture(scope="session")
def client():
    assert config.WAREHOUSE_PATH.exists(), "No warehouse: run 'uv run poe refresh' first"
    return TestClient(app)


@pytest.fixture(scope="session")
def wh():
    """Our own read-only connection for the independent SQL (never goes through the API code)."""
    con = duckdb.connect(str(config.WAREHOUSE_PATH), read_only=True)
    yield con
    con.close()
