"""Reconciliation: hand-written SQL straight on the raw Parquet files must give the same numbers as
the dbt-built warehouse. The raw side uses its own in-memory DuckDB connection, so it can never
read a dbt model by accident.

Needs generated data AND a built warehouse: run `uv run poe refresh` (or `poe pipeline`; a plain `poe build`
also needs `poe generate` + `poe generate-experiment` first, because quality_summary includes the experiment's
sample-ratio row).
"""

import copy
import importlib.util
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
    con.read_parquet(str(RAW / "raw_events.parquet")).create_view("ev")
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
            select distinct event_id, event_timestamp, transaction_id, purchase_revenue
            from ev
            where event_name = 'purchase' and user_id is not null and session_id is not null
        ),
        orders as (
            -- One order per transaction_id; a purchase without one is an order on its own.
            -- One revenue value per order: the earliest purchase event's, same rule as fct_orders.
            select
                coalesce(transaction_id, event_id)                                    as order_key,
                arg_min(purchase_revenue, struct_pack(event_timestamp, event_id))     as revenue,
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
    raw_rows, raw_kept, raw_sessions = raw.sql(
        """
        with usable as (
            -- one copy per event (duplicates are exact copies), with a session and a contract event name
            select distinct * from ev
            where user_id is not null and session_id is not null
              and event_name in ('session_start', 'page_view', 'view_item', 'add_to_cart', 'begin_checkout', 'purchase')
        )
        select (select count(*) from ev), count(*), count(distinct (user_id, session_id))
        from usable
        """
    ).fetchone()
    by_status = dict(
        warehouse.sql("select row_status, count(*) from int_events_flagged group by row_status").fetchall()
    )
    kept_rows = warehouse.sql("select count(*) from int_session_events").fetchone()[0]
    sessions = warehouse.sql("select count(*) from fct_sessions").fetchone()[0]

    assert sum(by_status.values()) == raw_rows
    assert by_status.pop("kept") == kept_rows == raw_kept
    assert sessions == raw_sessions
    planted = {category: info["rows"] for category, info in manifest["invalid_rows"].items()}
    reasons = ("duplicate_event_id", "missing_session_id", "unknown_event_name")
    assert by_status == {reason: planted[reason] for reason in reasons if planted[reason]}


def load_reconcile():
    """Import data_pipeline/checks/reconcile.py (a script, not a package)."""
    spec = importlib.util.spec_from_file_location("reconcile", REPO_ROOT / "data_pipeline" / "checks" / "reconcile.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_reconcile_catches_a_mismatch(manifest, warehouse, capsys):
    """reconcile.py is all green on the real data, and fails (exit 1) when one manifest number is off."""
    reconcile = load_reconcile()
    raw = reconcile.connect_raw()
    checks = reconcile.collect_checks(manifest, raw, warehouse)
    assert all(expected == actual for _, _, expected, actual in checks)

    wrong = copy.deepcopy(manifest)
    wrong["row_counts"]["raw_events.parquet"] += 1
    bad = reconcile.collect_checks(wrong, raw, warehouse)
    raw.close()
    assert [name for _, name, expected, actual in bad if expected != actual] == ["raw_events rows = manifest"]
    assert reconcile.print_table(bad) == 1
    assert "FAIL" in capsys.readouterr().out


# ---------- Experiment: separate dataset, never in the observational tables ----------


def test_experiment_reconciles_and_stays_separate(warehouse):
    """reconcile.py's experiment checks are all green (manifest -> raw -> staging -> mart, 0 experiment users in
    observational raw data and facts)."""
    reconcile = load_reconcile()
    experiment = json.loads((reconcile.EXPERIMENT_RAW / "manifest.json").read_text(encoding="utf-8"))
    raw = reconcile.connect_raw()
    checks = reconcile.collect_experiment_checks(experiment, raw, warehouse)
    raw.close()
    assert [name for _, name, expected, actual in checks if expected != actual] == []


def test_no_table_mixes_experiment_and_observational_users(warehouse):
    """Every warehouse table with a user_id column holds only one kind of user: experiment tables only exp_ ids,
    every other table only usr_ ids. (Observational marts have no user_id; their totals equal the observational raw
    rows, see test_orders_and_revenue_match_raw and reconcile.py.)"""
    tables = [
        t
        for (t,) in warehouse.sql(
            "select table_name from information_schema.columns where column_name = 'user_id' order by table_name"
        ).fetchall()
    ]
    assert {"stg_experiment_assignments", "int_experiment_users", "fct_sessions", "fct_orders"} <= set(tables)
    for table in tables:
        prefix, other = ("exp_", "usr_") if "experiment" in table else ("usr_", "exp_")
        mine, wrong = warehouse.sql(
            f"select count(*) filter (where starts_with(user_id, '{prefix}')), "
            f"count(*) filter (where starts_with(user_id, '{other}')) from {table}"
        ).fetchone()
        assert mine > 0 and wrong == 0, table


def test_observational_raw_folder_has_no_experiment_files():
    assert sorted(p.name for p in RAW.iterdir()) == ["manifest.json", "raw_event_items.parquet", "raw_events.parquet"]
