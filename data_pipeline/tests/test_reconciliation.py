"""Reconciliation: hand-written SQL straight on the raw Parquet files must give the same numbers as
the dbt-built warehouse. The raw side uses its own in-memory DuckDB connection, so it can never
read a dbt model by accident.

Needs generated data AND a built warehouse: run `uv run poe refresh` (or `poe generate` + `poe build`).
"""

import json
from pathlib import Path

import duckdb
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE = "synthetic"  # shortcut: reconciles the synthetic source only; extend when the GA4 importer exists
RAW = REPO_ROOT / "data" / "raw" / SOURCE
WAREHOUSE = REPO_ROOT / "data" / "warehouse" / f"{SOURCE}.duckdb"


@pytest.fixture(scope="module")
def manifest():
    return json.loads((RAW / "manifest.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def raw():
    """In-memory DuckDB that only sees the raw Parquet file (view `ev` = raw_events)."""
    assert (RAW / "raw_events.parquet").exists(), "No raw data: run 'uv run poe generate' first"
    con = duckdb.connect()
    con.execute(f"create view ev as select * from read_parquet('{(RAW / 'raw_events.parquet').as_posix()}')")
    yield con
    con.close()


@pytest.fixture(scope="module")
def warehouse():
    """The dbt-built warehouse, opened read-only so the test can't change it."""
    assert WAREHOUSE.exists(), "No warehouse: run 'uv run poe build' first"
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    yield con
    con.close()


def test_orders_and_revenue_match_raw(raw, warehouse, manifest):
    """Order count, revenue and fallback ids from raw SQL = fct_orders. Duplicates add no orders."""
    raw_orders, raw_revenue, raw_fallbacks, raw_purchase_rows = raw.sql(
        """
        with purchase_events as (
            -- Planted duplicates are exact copies: DISTINCT keeps one of each.
            -- Like the models, only purchases with a usable session count (none are planted without one).
            select distinct event_id, transaction_id, purchase_revenue
            from ev
            where event_name = 'purchase' and user_id is not null and session_id is not null
        ),
        orders as (
            -- One order per transaction_id; a purchase without one is an order on its own.
            select
                coalesce(transaction_id, event_id) as order_key,
                min(purchase_revenue)              as revenue,   -- one value per order
                bool_or(transaction_id is null)    as is_fallback
            from purchase_events
            group by order_key
        )
        select
            count(*),
            sum(revenue),
            count(*) filter (where is_fallback),
            (select count(*) from ev where event_name = 'purchase')
        from orders
        """
    ).fetchone()
    model_orders, model_revenue, model_fallbacks = warehouse.sql(
        "select count(*), sum(purchase_revenue), count(*) filter (where is_fallback_order_id) from fct_orders"
    ).fetchone()

    assert model_orders == raw_orders > 0
    assert model_revenue == raw_revenue
    planted = manifest["invalid_rows"]
    # Every planted purchase without a transaction_id became exactly one fallback order (10 by default).
    assert model_fallbacks == raw_fallbacks == planted["purchase_missing_transaction_id"]["rows"]
    # The duplicated purchase rows (5 by default) did not create extra orders.
    assert model_orders == raw_purchase_rows - planted["duplicate_event_id"]["purchase_rows"]


def test_every_raw_event_row_is_accounted_for(raw, warehouse, manifest):
    """Raw event rows = kept rows + excluded rows, and each exclusion reason matches the manifest."""
    raw_rows = raw.sql("select count(*) from ev").fetchone()[0]
    by_status = dict(warehouse.sql("select row_status, count(*) from int_events_flagged group by row_status").fetchall())
    kept_rows = warehouse.sql("select count(*) from int_session_events").fetchone()[0]

    assert sum(by_status.values()) == raw_rows
    assert by_status.pop("kept") == kept_rows
    planted = {category: info["rows"] for category, info in manifest["invalid_rows"].items()}
    reasons = ("duplicate_event_id", "missing_session_id", "unknown_event_name")
    assert by_status == {reason: planted[reason] for reason in reasons if planted[reason]}
