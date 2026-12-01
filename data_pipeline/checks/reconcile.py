"""Reconcile counts and revenue at every layer: manifest -> raw -> staging -> intermediate -> facts -> marts.

"Expected" numbers come from manifest.json or from hand-written SQL straight on the raw Parquet files
(an in-memory DuckDB that can't see any dbt model). "Actual" numbers come from the dbt-built
warehouse, opened read-only. Prints a PASS/FAIL table and exits with code 1 on any mismatch.
The 'experiment' layer does the same for the synthetic A/B test (data/raw/experiment/) and proves none of its
users reached the observational raw data or facts.

Needs generated data and a built warehouse. Run from anywhere in the repo:  uv run poe reconcile
"""

import json
import os
import sys
from pathlib import Path

import duckdb

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE = os.environ.get("COMMERCEPULSE_SOURCE", "synthetic")
RAW = REPO_ROOT / "data" / "raw" / SOURCE
WAREHOUSE = REPO_ROOT / "data" / "warehouse" / f"{SOURCE}.duckdb"
EXPERIMENT_RAW = REPO_ROOT / "data" / "raw" / "experiment"  # the synthetic A/B test, never mixed with RAW
VALID_EVENT_NAMES = ("session_start", "page_view", "view_item", "add_to_cart", "begin_checkout", "purchase")

# Raw-side building blocks, written independently of the dbt models.
RAW_CTES = f"""
with usable as (
    -- one copy per event (planted duplicates are exact copies), with a session and a contract event name
    select distinct * from ev
    where user_id is not null and session_id is not null and event_name in {VALID_EVENT_NAMES}
),
orders as (
    -- one order per transaction_id (a purchase without one is its own order), earliest purchase event wins
    select * from usable
    where event_name = 'purchase'
    qualify row_number() over (partition by coalesce(transaction_id, event_id) order by event_timestamp, event_id) = 1
),
sessions as (
    select
        user_id, session_id,
        bool_or(event_name = 'view_item')                                   as has_view,
        bool_or(event_name = 'add_to_cart')                                 as has_cart,
        bool_or(event_name = 'begin_checkout')                              as has_checkout,
        bool_or(event_name = 'purchase')                                    as has_purchase,
        min(event_timestamp) filter (where event_name = 'add_to_cart')    as first_cart,
        min(event_timestamp) filter (where event_name = 'begin_checkout') as first_checkout
    from usable
    group by user_id, session_id
)
"""


def connect_raw():
    raw = duckdb.connect()
    raw.execute("set TimeZone = 'UTC'")  # dates are UTC, never this computer's time zone
    raw.read_parquet(str(RAW / "raw_events.parquet")).create_view("ev")
    raw.read_parquet(str(RAW / "raw_event_items.parquet")).create_view("it")
    return raw


def collect_checks(manifest, raw, wh):
    """Return a list of (layer, check, expected, actual)."""

    def r(sql):  # one row from raw
        return raw.sql(RAW_CTES + sql).fetchone()

    def w(sql):  # one row from the warehouse
        return wh.sql(sql).fetchone()

    planted = {category: info["rows"] for category, info in manifest["invalid_rows"].items()}
    out_of_order = manifest["out_of_order_sessions"]
    checks = []

    def add(layer, name, expected, actual):
        checks.append((layer, name, expected, actual))

    # ---------- manifest -> raw ----------
    raw_events, raw_items = r("select (select count(*) from ev), (select count(*) from it)")
    add("raw", "raw_events rows = manifest", manifest["row_counts"]["raw_events.parquet"], raw_events)
    add("raw", "raw_event_items rows = manifest", manifest["row_counts"]["raw_event_items.parquet"], raw_items)
    found = dict(
        zip(
            ["missing_session_id", "unknown_event_name", "purchase_missing_transaction_id"],
            r(f"""select count(*) filter (where session_id is null),
                     count(*) filter (where event_name not in {VALID_EVENT_NAMES}),
                     count(*) filter (where event_name = 'purchase' and transaction_id is null)
              from (select distinct * from ev) as one_copy  -- once per event, not per duplicate copy
              """),
            strict=True,
        )
    )
    found["duplicate_event_id"] = r("select count(*) - count(distinct event_id) from ev")[0]
    found["negative_price"] = r("select count(*) from it where price < 0")[0]
    for category, count in found.items():
        add("raw", f"planted {category} = manifest", planted[category], count)
    # shortcut: only planted sessions are out of order in synthetic data; a real source needs its own rule here
    ooo_sessions, ooo_with_purchase = r(
        "select count(*), count(*) filter (where has_purchase) from sessions where first_checkout < first_cart"
    )
    add("raw", "out-of-order sessions = manifest", out_of_order["sessions"], ooo_sessions)
    add("raw", "out-of-order sessions with purchase = manifest", out_of_order["with_purchase"], ooo_with_purchase)

    # ---------- raw -> staging ----------
    raw_revenue_all_rows = r("select sum(purchase_revenue) from ev")[0]
    add("staging", "stg_events rows = raw", raw_events, w("select count(*) from stg_events")[0])
    add("staging", "stg_event_items rows = raw", raw_items, w("select count(*) from stg_event_items")[0])
    add(
        "staging",
        "stg_events purchase_revenue (all rows) = raw",
        raw_revenue_all_rows,
        w("select sum(purchase_revenue) from stg_events")[0],
    )

    # ---------- intermediate ----------
    kept, sessions, converted = r(
        "select (select count(*) from usable), count(*), count(*) filter (where has_purchase) from sessions"
    )
    by_status = dict(wh.sql("select row_status, count(*) from int_events_flagged group by row_status").fetchall())
    add("intermediate", "int_events_flagged rows = raw", raw_events, sum(by_status.values()))
    add("intermediate", "int_session_events rows = raw usable", kept, w("select count(*) from int_session_events")[0])
    add("intermediate", "flagged 'kept' = raw usable", kept, by_status.get("kept", 0))
    for reason in ("duplicate_event_id", "missing_session_id", "unknown_event_name"):
        add("intermediate", f"flagged '{reason}' = manifest", planted[reason], by_status.get(reason, 0))
    add(
        "intermediate",
        "int_session_funnel rows = raw sessions",
        sessions,
        w("select count(*) from int_session_funnel")[0],
    )

    # ---------- facts ----------
    orders, revenue, item_revenue, units = r("""
        select count(*), sum(purchase_revenue),
               (select sum(item_revenue) from it where event_id in (select event_id from orders)),
               (select sum(quantity) from it where event_id in (select event_id from orders))
        from orders""")
    add("facts", "fct_sessions rows = raw sessions", sessions, w("select count(*) from fct_sessions")[0])
    add(
        "facts",
        "fct_sessions converted = raw",
        converted,
        w("select count(*) filter (where has_purchase) from fct_sessions")[0],
    )
    fct_orders, fct_revenue, fallbacks = w(
        "select count(*), sum(purchase_revenue), count(*) filter (where is_fallback_order_id) from fct_orders"
    )
    add("facts", "fct_orders rows = raw orders", orders, fct_orders)
    add("facts", "fct_orders revenue = raw", revenue, fct_revenue)
    add("facts", "fct_orders fallback ids = manifest", planted["purchase_missing_transaction_id"], fallbacks)
    fct_item_revenue, fct_units = w("select sum(item_revenue), sum(quantity) from fct_order_items")
    add("facts", "fct_order_items item_revenue = raw", item_revenue, fct_item_revenue)
    add("facts", "fct_order_items units = raw", units, fct_units)

    # ---------- marts ----------
    for mart in ("mart_daily_performance", "mart_channel_performance"):
        m_sessions, m_converted, m_orders, m_revenue = w(
            f"select sum(sessions), sum(converted_sessions), sum(orders), sum(revenue) from {mart}"
        )
        add("marts", f"{mart} sessions = raw", sessions, m_sessions)
        add("marts", f"{mart} converted_sessions = raw", converted, m_converted)
        add("marts", f"{mart} orders = raw", orders, m_orders)
        add("marts", f"{mart} revenue = raw", revenue, m_revenue)

    # Strict funnel. Out-of-order sessions stop at the cart step, so checkout and purchase are expected
    # to be LOWER than the unordered counts by exactly those sessions. That gap is correct, not a mismatch.
    viewed, carted, checked_out = r(
        "select count(*) filter (where has_view), count(*) filter (where has_cart),"
        " count(*) filter (where has_checkout) from sessions"
    )
    funnel = w(
        "select sum(sessions), sum(reached_view), sum(reached_cart), sum(reached_checkout), sum(reached_purchase)"
        " from mart_funnel"
    )
    add("marts", "mart_funnel sessions = raw", sessions, funnel[0])
    add("marts", "mart_funnel reached_view = raw sessions with view", viewed, funnel[1])
    add("marts", "mart_funnel reached_cart = raw sessions with cart", carted, funnel[2])
    add(
        "marts",
        "mart_funnel reached_checkout = raw with checkout - out-of-order",
        checked_out - ooo_sessions,
        funnel[3],
    )
    add(
        "marts",
        "mart_funnel reached_purchase = raw converted - out-of-order with purchase",
        converted - ooo_with_purchase,
        funnel[4],
    )

    p_revenue, p_units = w("select sum(item_revenue), sum(units_sold) from mart_product_performance")
    add("marts", "mart_product_performance item_revenue = raw item revenue", item_revenue, p_revenue)
    add("marts", "mart_product_performance item_revenue = raw order revenue (not added)", revenue, p_revenue)
    add("marts", "mart_product_performance units = raw", units, p_units)

    buyers, complete_repeat = r("""
        , first_orders as (
            select user_id, date_trunc('month', min(event_date)) as cohort_month from orders group by user_id
        )
        , repeat_months as (
            select distinct o.user_id, f.cohort_month,
                   datediff('month', f.cohort_month, date_trunc('month', o.event_date)) as month_number
            from orders as o inner join first_orders as f using (user_id))
        -- buyers only appear in the mart when there is a month 1, i.e. the data spans 2+ calendar months
        select case when datediff('month', (select min(cohort_month) from first_orders),
                                  date_trunc('month', (select max(event_date) from usable))) >= 1
                    then (select count(*) from first_orders) else 0 end,
               count(*) filter (where month_number >= 1 and cast(cohort_month + to_months(month_number + 1)
                                - interval 1 day as date) <= (select max(event_date) from usable))
        from repeat_months""")
    c_buyers, c_repeat, c_incomplete_shown = w("""
        select coalesce(sum(cohort_users) filter (where month_number = 1), 0),
               coalesce(sum(repeat_buyers) filter (where is_complete), 0),  -- no complete cell -> 0, not null
               count(*) filter (where not is_complete and repeat_buyers is not null)
        from mart_purchase_cohorts""")
    add("marts", "mart_purchase_cohorts buyers = raw", buyers, c_buyers)
    add("marts", "mart_purchase_cohorts repeat buyers (complete cells) = raw", complete_repeat, c_repeat)
    add("marts", "mart_purchase_cohorts incomplete cells with a value", 0, c_incomplete_shown)

    add(
        "quality",
        "quality_summary checks with status 'fail'",
        0,
        w("select count(*) from quality_summary where status = 'fail'")[0],
    )
    return checks


def collect_experiment_checks(manifest, raw, wh):
    """The synthetic A/B test: manifest -> raw -> staging -> mart, and proof it never reached the observational
    tables. Returns (layer, check, expected, actual) like collect_checks."""
    a, e = (str(EXPERIMENT_RAW / f) for f in ("experiment_assignments.parquet", "experiment_events.parquet"))
    checks = []
    raw_a, raw_e = raw.execute(
        "select (select count(*) from read_parquet($a)), (select count(*) from read_parquet($e))", {"a": a, "e": e}
    ).fetchone()
    checks.append(
        ("experiment", "assignments rows = manifest", manifest["row_counts"]["experiment_assignments.parquet"], raw_a)
    )
    checks.append(("experiment", "events rows = manifest", manifest["row_counts"]["experiment_events.parquet"], raw_e))
    checks.append(
        (
            "experiment",
            "stg_experiment_assignments rows = raw",
            raw_a,
            wh.sql("select count(*) from stg_experiment_assignments").fetchone()[0],
        )
    )
    checks.append(
        (
            "experiment",
            "stg_experiment_events rows = raw",
            raw_e,
            wh.sql("select count(*) from stg_experiment_events").fetchone()[0],
        )
    )
    # Per arm straight from raw: users, and users with a purchase after their assignment.
    raw_arms = dict(
        raw.execute(
            """select variant, [count(*), count(*) filter (where exists (
                      select 1 from read_parquet($e) as ev
                      where ev.user_id = asg.user_id and ev.event_timestamp > asg.assigned_at))]
           from read_parquet($a) as asg group by variant""",
            {"a": a, "e": e},
        ).fetchall()
    )
    mart = wh.sql("""select control_users, control_conversions, treatment_users, treatment_conversions
                     from mart_experiment_results where experiment_id = 'checkout_button_test'""").fetchone()
    mart = mart or (None,) * 4
    for i, arm in enumerate(("control", "treatment")):
        raw_arms.setdefault(arm, [0, 0])  # an empty arm has no group-by row
        checks.append(("experiment", f"{arm} users: raw = manifest", manifest["arms"][arm]["users"], raw_arms[arm][0]))
        checks.append(
            (
                "experiment",
                f"{arm} conversions: raw = manifest",
                manifest["arms"][arm]["converted_users"],
                raw_arms[arm][1],
            )
        )
        checks.append(("experiment", f"mart {arm} users = raw", raw_arms[arm][0], mart[2 * i]))
        checks.append(("experiment", f"mart {arm} conversions = raw", raw_arms[arm][1], mart[2 * i + 1]))
    # Isolation: no experiment user id in the observational raw file or facts.
    raw_mixed = raw.sql("select count(*) from ev where starts_with(user_id, 'exp_')").fetchone()[0]
    checks.append(("experiment", "experiment user ids in observational raw_events", 0, raw_mixed))
    for table in ("fct_sessions", "fct_orders"):
        mixed = wh.sql(
            f"select count(*) from {table} where user_id in (select user_id from stg_experiment_assignments)"
        ).fetchone()[0]
        checks.append(("experiment", f"experiment users in {table}", 0, mixed))
    return checks


def print_table(checks):
    """Plain ASCII, so it prints in any Windows console."""
    header = ("LAYER", "CHECK", "EXPECTED", "ACTUAL", "RESULT")
    rows = [
        (layer, name, str(expected), str(actual), "PASS" if expected == actual else "FAIL")
        for layer, name, expected, actual in checks
    ]
    widths = [max(len(row[i]) for row in [header, *rows]) for i in range(len(header))]
    line = "  ".join("-" * width for width in widths)
    print(line)
    for row in [header, None, *rows]:
        print(line if row is None else "  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)))
    print(line)
    return sum(row[4] == "FAIL" for row in rows)


def main():
    for path, fix in [
        (RAW / "manifest.json", "uv run poe generate"),
        (EXPERIMENT_RAW / "manifest.json", "uv run poe generate-experiment"),
        (WAREHOUSE, "uv run poe build"),
    ]:
        if not path.exists():
            sys.exit(f"Missing {path}. Run: {fix}")
    manifest = json.loads((RAW / "manifest.json").read_text(encoding="utf-8"))
    # shortcut: the checks assume the synthetic generator's planted rows; extend when the GA4 importer exists
    if "invalid_rows" not in manifest or "out_of_order_sessions" not in manifest:
        sys.exit(f"reconcile.py only supports synthetic data with planted rows for now (source '{SOURCE}').")
    raw = connect_raw()
    wh = duckdb.connect(str(WAREHOUSE), read_only=True)
    try:
        experiment = json.loads((EXPERIMENT_RAW / "manifest.json").read_text(encoding="utf-8"))
        checks = collect_checks(manifest, raw, wh) + collect_experiment_checks(experiment, raw, wh)
    finally:
        raw.close()
        wh.close()

    print(f"Reconciliation for source '{SOURCE}'")
    failed = print_table(checks)
    if failed:
        print(f"RECONCILE FAILED: {failed} of {len(checks)} checks do not match.")
        sys.exit(1)
    print(f"RECONCILE PASSED: all {len(checks)} checks match.")


if __name__ == "__main__":
    main()
