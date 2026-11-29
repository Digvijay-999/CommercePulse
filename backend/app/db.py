"""Database access: one short-lived, read-only DuckDB connection per request."""

import duckdb
from fastapi import HTTPException

from app import config


def connect() -> duckdb.DuckDBPyConnection:
    """Open the warehouse read-only. Missing or locked file -> 503 with a clear message."""
    path = config.WAREHOUSE_PATH
    if not path.exists():
        raise HTTPException(503, f"Warehouse not found at {path}. Build it first: uv run poe refresh")
    try:
        return duckdb.connect(str(path), read_only=True)
    except duckdb.Error as exc:
        # Usually a running `dbt build` holds the write lock (Windows locks the whole file).
        raise HTTPException(503, f"Warehouse can't be opened right now (locked by a build?): {exc}") from exc


def get_db():
    """FastAPI dependency: open before the endpoint runs, always close after (like Express middleware)."""
    con = connect()
    try:
        yield con
    finally:
        con.close()
