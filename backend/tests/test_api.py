"""API tests: every number the API returns must equal independent SQL written straight on the fct_ tables
(not the marts the API reads), bad input must give 422, and the database must be read-only."""

import json
import re
from decimal import Decimal

import duckdb
import pytest

from app import config, db

API = "/api/v1"

# (query params, same filters as SQL values). Dates are inclusive.
FILTER_COMBOS = [
    {},
    {"start_date": "2026-06-01", "end_date": "2026-06-30", "device": "mobile"},
    {"start_date": "2026-08-01", "end_date": "2026-09-30", "channel": "Email"},
    {"start_date": "2026-07-10", "end_date": "2026-07-20", "device": "tablet", "channel": "Paid Search"},
]


def sql_params(q: dict) -> dict:
    return {
        "start": q.get("start_date", "2026-05-01"),
        "end": q.get("end_date", "2026-10-27"),
        "device": q.get("device"),
        "channel": q.get("channel"),
    }


def where(date_col: str) -> str:
    return (f"{date_col} between $start::date and $end::date"
            " and ($device is null or device_category = $device) and ($channel is null or channel = $channel)")


def get_ok(client, path, **params):
    r = client.get(API + path, params=params)
    assert r.status_code == 200, r.text
    return r.json()


# ---------- Overview ----------

@pytest.mark.parametrize("q", FILTER_COMBOS, ids=lambda q: ",".join(q.values()) or "defaults")
def test_overview_kpis_match_independent_sql(client, wh, q):
    p = sql_params(q)
    sessions, users, converted = wh.execute(
        f"select count(*), count(distinct user_id), count(*) filter (where has_purchase) from fct_sessions where {where('session_date')}",
        p,
    ).fetchone()
    orders, revenue, aov = wh.execute(
        f"""select count(*), round(coalesce(sum(purchase_revenue), 0), 2)::double,
                   round(sum(purchase_revenue) / nullif(count(*), 0), 2)::double
            from fct_orders where {where('order_date')}""",
        p,
    ).fetchone()
    (conversion,) = wh.execute("select round($c / nullif($s, 0), 4)::double", {"c": converted, "s": sessions}).fetchone()
    expected = {"sessions": sessions, "users": users, "orders": orders, "revenue": revenue,
                "average_order_value": aov, "session_conversion_rate": conversion}

    body = get_ok(client, "/overview", **q)
    assert body["kpis"] == expected
    assert sessions > 0 and orders > 0

    # The documented mart SQL (docs/metric-definitions.md) gives the same numbers.
    mart = wh.execute(
        f"""select sum(sessions), sum(orders), round(sum(revenue), 2)::double,
                   round(sum(revenue) / nullif(sum(orders), 0), 2)::double,
                   round(sum(converted_sessions) / nullif(sum(sessions), 0), 4)::double
            from mart_daily_performance where {where('report_date')}""",
        p,
    ).fetchone()
    assert mart == (sessions, orders, revenue, aov, conversion)

    # The daily trend adds up to the KPI cards, one point per day.
    trend = body["daily_trend"]
    assert trend[0]["report_date"] == p["start"] and trend[-1]["report_date"] == p["end"]
    assert sum(d["sessions"] for d in trend) == sessions
    assert sum(d["orders"] for d in trend) == orders
    assert float(sum(Decimal(str(d["revenue"])) for d in trend)) == revenue


def test_revenue_has_no_float_noise(client):
    for d in get_ok(client, "/overview")["daily_trend"]:
        assert d["revenue"] == round(d["revenue"], 2)


# ---------- Funnel ----------

@pytest.mark.parametrize("q", FILTER_COMBOS[:3], ids=lambda q: ",".join(q.values()) or "defaults")
def test_funnel_matches_session_level_sql(client, wh, q):
    r = wh.execute(
        f"""select count(*),
                   count(*) filter (where f.reached_view), count(*) filter (where f.reached_cart),
                   count(*) filter (where f.reached_checkout), count(*) filter (where f.reached_purchase)
            from fct_sessions s join int_session_funnel f using (user_id, session_id)
            where {where('s.session_date')}""",
        sql_params(q),
    ).fetchone()
    body = get_ok(client, "/funnel", **q)
    assert body["sessions"] == r[0]
    assert [s["sessions_reached"] for s in body["steps"]] == list(r[1:])
    assert [s["step"] for s in body["steps"]] == ["view_item", "add_to_cart", "begin_checkout", "purchase"]
    assert body["steps"][1]["rate_from_previous_step"] == round(r[2] / r[1], 4)
    assert body["steps"][0]["rate_from_previous_step"] is None


# ---------- Cohorts ----------

FIRST_ORDERS = """
    select user_id,
           date_trunc('month', arg_min(order_date, ordered_at))::date as cohort_month,
           arg_min(device_category, ordered_at)                       as device
    from fct_orders group by user_id
"""


def cohort_sql(wh):
    """Independent cohort numbers from fct_orders: buyers per cohort month, repeat buyers per (cohort, month)."""
    users = dict(wh.sql(f"select cohort_month::varchar, count(*) from ({FIRST_ORDERS}) group by 1").fetchall())
    repeats = {(c, m): n for c, m, n in wh.sql(
        f"""select f.cohort_month::varchar,
                   date_diff('month', f.cohort_month, date_trunc('month', o.order_date)) as month_number,
                   count(distinct o.user_id)
            from fct_orders o join ({FIRST_ORDERS}) f using (user_id)
            group by 1, 2 having month_number > 0"""
    ).fetchall()}
    return users, repeats


def test_cohorts_match_order_level_sql(client, wh):
    users, repeats = cohort_sql(wh)
    cells = get_ok(client, "/cohorts")["cells"]
    assert {c["cohort_month"] for c in cells} == set(users)
    for c in cells:
        assert c["cohort_users"] == users[c["cohort_month"]]
        if c["is_complete"]:  # complete cells with nobody buying again must be a real 0
            expected = repeats.get((c["cohort_month"], c["month_number"]), 0)
            assert c["repeat_buyers"] == expected
            assert c["repeat_rate"] == round(expected / c["cohort_users"], 4)


def test_cohort_date_filter_selects_cohort_months(client):
    cells = get_ok(client, "/cohorts", start_date="2026-06-15", end_date="2026-07-31")["cells"]
    assert {c["cohort_month"] for c in cells} == {"2026-06-01", "2026-07-01"}


def test_incomplete_cohort_cells_are_null_not_zero(client):
    cells = get_ok(client, "/cohorts")["cells"]
    complete = [c for c in cells if c["is_complete"]]
    assert len(complete) == 10  # May 1-4, June 1-3, July 1-2, August 1 (docs/metric-definitions.md)
    for c in cells:
        if not c["is_complete"]:
            assert c["repeat_buyers"] is None and c["repeat_rate"] is None


def test_cohort_filters_use_first_order_device(client, wh):
    expected = dict(wh.sql(
        f"select cohort_month::varchar, count(*) from ({FIRST_ORDERS}) where device = 'mobile' group by 1"
    ).fetchall())
    cells = get_ok(client, "/cohorts", device="mobile")["cells"]
    assert {c["cohort_month"]: c["cohort_users"] for c in cells if c["month_number"] == 1} == expected


# ---------- Products ----------

def product_sql(wh, q: dict, order_by: str = "revenue desc, item_id") -> list[dict]:
    p = sql_params(q) | {"category": q.get("category")}
    cur = wh.execute(
        f"""select i.item_id, sum(i.quantity)::bigint as units_sold, round(sum(i.item_revenue), 2)::double as revenue
            from fct_order_items i join fct_orders o using (order_id)
            where {where('o.order_date')} and ($category is null or i.item_category = $category)
            group by i.item_id order by {order_by}""",
        p,
    )
    return [dict(zip(("item_id", "units_sold", "revenue"), r)) for r in cur.fetchall()]


@pytest.mark.parametrize("q", [{}, {"category": "Books", "device": "desktop"},
                               {"start_date": "2026-09-01", "end_date": "2026-09-30", "channel": "Direct"}])
def test_products_match_item_level_sql(client, wh, q):
    expected = product_sql(wh, q)
    body = get_ok(client, "/products", page_size=100, **q)
    assert body["total_items"] == len(expected)
    assert [{k: i[k] for k in ("item_id", "units_sold", "revenue")} for i in body["items"]] == expected[:100]
    if "category" in q:
        assert {i["item_category"] for i in body["items"]} == {q["category"]}


def test_products_pagination_and_sorting(client, wh):
    expected = [r["item_id"] for r in product_sql(wh, {}, "item_id")]
    assert len(expected) == 89
    seen = []
    for page in range(1, 6):
        body = get_ok(client, "/products", sort="item_id", order="asc", page=page, page_size=20)
        assert body["total_pages"] == 5
        seen += [i["item_id"] for i in body["items"]]
    assert seen == expected  # every product exactly once, no overlap between pages
    assert get_ok(client, "/products", page=99)["items"] == []
    units = [i["units_sold"] for i in get_ok(client, "/products", sort="units_sold", order="asc", page_size=100)["items"]]
    assert units == sorted(units)
    names = {r[0]: r[1] for r in wh.sql("select item_id, any_value(item_name) from fct_order_items group by 1").fetchall()}
    items = get_ok(client, "/products", sort="item_name", order="asc", page_size=100)["items"]
    assert [i["item_name"] for i in items] == sorted(i["item_name"] for i in items)
    assert all(i["item_name"] == names[i["item_id"]] for i in items)


def test_empty_result_gives_null_rates_not_zero(client, wh):
    # A single day + device + channel with sessions but no orders (found in the data, not guessed).
    day, device, channel = wh.sql(
        """select s.session_date::varchar, s.device_category, s.channel from fct_sessions s
           where not exists (select 1 from fct_orders o where o.order_date = s.session_date
                             and o.device_category = s.device_category and o.channel = s.channel)
           order by all limit 1"""
    ).fetchone()
    kpis = get_ok(client, "/overview", start_date=day, end_date=day, device=device, channel=channel)["kpis"]
    assert kpis["orders"] == 0 and kpis["revenue"] == 0
    assert kpis["average_order_value"] is None


# ---------- Channels ----------

def test_channels_match_independent_sql(client, wh):
    q = {"start_date": "2026-06-01", "end_date": "2026-08-31", "device": "mobile"}
    p = sql_params(q)
    sessions = {c: (s, conv) for c, s, conv in wh.execute(
        f"select channel, count(*), count(*) filter (where has_purchase) from fct_sessions where {where('session_date')} group by 1", p
    ).fetchall()}
    orders = {c: (n, rev) for c, n, rev in wh.execute(
        f"select channel, count(*), round(sum(purchase_revenue), 2)::double from fct_orders where {where('order_date')} group by 1", p
    ).fetchall()}
    body = get_ok(client, "/channels", **q)
    assert {c["channel"] for c in body["channels"]} == set(sessions)
    for c in body["channels"]:
        s, conv = sessions[c["channel"]]
        n, rev = orders.get(c["channel"], (0, 0.0))
        assert (c["sessions"], c["orders"], c["revenue"]) == (s, n, rev)
        assert c["session_conversion_rate"] == round(conv / s, 4)


# ---------- Validation: 422 ----------

@pytest.mark.parametrize("path,params", [
    ("/overview", {"start_date": "2026-13-01"}),                         # not a date
    ("/overview", {"end_date": "yesterday"}),                            # not a date
    ("/overview", {"start_date": "2026-07-01", "end_date": "2026-06-01"}),  # start after end
    ("/overview", {"start_date": "2025-01-01"}),                         # outside coverage
    ("/overview", {"end_date": "2027-01-01"}),                           # outside coverage
    ("/overview", {"device": "phone"}),                                  # unknown device
    ("/funnel", {"channel": "Carrier Pigeon"}),                          # unknown channel
    ("/products", {"category": "Weapons"}),                              # unknown category
    ("/products", {"sort": "price"}),                                    # sort field not in the whitelist
    ("/products", {"sort": "revenue; DROP TABLE x"}),                    # injection-style sort
    ("/products", {"order": "sideways"}),
    ("/products", {"page_size": 101}),                                   # page_size too big
    ("/products", {"page": 0}),
    ("/products", {"page": 10**18}),                                    # would overflow OFFSET
    ("/overview", {"device": "mobile' OR '1'='1"}),                      # injection-style filter
    ("/channels", {"channel": "Direct'; DROP TABLE fct_orders; --"}),
    ("/overview", {"category": "Books"}),                                # category only applies to /products
    ("/overview", {"devce": "mobile"}),                                  # typo: unknown parameter
    ("/experiments/DROP TABLE x", {}),                                   # experiment id must be a slug
    ("/quality", {"device": "mobile"}),                                  # /quality takes no parameters
    ("/metadata", {"device": "mobile"}),                                 # nor do these three
    ("/experiments/checkout_test", {"start_date": "2026-06-01"}),
    ("/health/ready", {"verbose": "1"}),
])
def test_invalid_input_returns_422(client, path, params):
    r = client.get(API + path, params=params)
    assert r.status_code == 422, r.text
    body = r.json()
    assert body["message"] and body["detail"]


def test_422_message_lists_allowed_values(client):
    msg = client.get(API + "/overview", params={"device": "phone"}).json()["message"]
    assert "phone" in msg and "desktop, mobile, tablet" in msg


def test_injection_attempts_change_nothing(client, wh):
    before = wh.sql("select count(*) from information_schema.tables").fetchone()
    client.get(API + "/products", params={"sort": "revenue; DROP TABLE x"})
    client.get(API + "/channels", params={"channel": "Direct'; DROP TABLE fct_orders; --"})
    assert wh.sql("select count(*) from information_schema.tables").fetchone() == before
    assert wh.sql("select count(*) from fct_orders").fetchone()[0] > 0


# ---------- Quality ----------

def test_quality_matches_quality_summary(client, wh):
    expected = wh.sql(
        """select check_name, check_type, severity, rows_affected, revenue_affected::double, expected_count, status,
                  description
           from quality_summary order by check_type, check_name"""
    ).fetchall()
    checks = get_ok(client, "/quality")["checks"]
    assert [tuple(c.values()) for c in checks] == expected
    assert {c["status"] for c in checks} <= {"pass", "warn"}  # a 'fail' would have stopped dbt build


def test_quality_shows_every_planted_row(client):
    manifest = json.loads(config.MANIFEST_PATH.read_text(encoding="utf-8"))
    checks = {c["check_name"]: c for c in get_ok(client, "/quality")["checks"]}
    planted = {name: v["rows"] for name, v in manifest["invalid_rows"].items()}
    planted["out_of_order_sessions"] = manifest["out_of_order_sessions"]["sessions"]
    planted["funnel_purchase_gap"] = manifest["out_of_order_sessions"]["with_purchase"]
    for name, n in planted.items():
        assert checks[name]["rows_affected"] == checks[name]["expected_count"] == n, name
        assert checks[name]["check_type"] == "tolerated" and checks[name]["status"] == ("warn" if n else "pass")


# ---------- Read-only and availability ----------

def test_connection_is_read_only():
    con = db.connect()
    try:
        with pytest.raises(duckdb.Error, match="read-only"):
            con.execute("create table should_fail as select 1")
    finally:
        con.close()


def test_missing_warehouse_returns_503(client, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "WAREHOUSE_PATH", tmp_path / "missing.duckdb")
    for path in ("/health/ready", "/overview", "/metadata"):
        r = client.get(API + path)
        assert r.status_code == 503
        assert "uv run poe refresh" in r.json()["message"]


def test_unopenable_warehouse_returns_503(client, monkeypatch, tmp_path):
    # Stand-in for a running dbt build: a writer in this process makes the read-only open fail. (A real build in
    # another process fails with an IOException, also a duckdb.Error, so it takes the same path.)
    path = tmp_path / "busy.duckdb"
    writer = duckdb.connect(str(path))
    try:
        monkeypatch.setattr(config, "WAREHOUSE_PATH", path)
        r = client.get(API + "/health/ready")
        assert r.status_code == 503
        assert "can't be opened" in r.json()["message"]
    finally:
        writer.close()


def test_half_built_warehouse_returns_503(client, monkeypatch, tmp_path):
    path = tmp_path / "empty.duckdb"
    duckdb.connect(str(path)).close()  # a valid but empty database: no marts
    monkeypatch.setattr(config, "WAREHOUSE_PATH", path)
    r = client.get(API + "/health/ready")
    assert r.status_code == 503
    assert "uv run poe build" in r.json()["message"]


# ---------- Every response: source + metric_version ----------

@pytest.mark.parametrize("path", [
    "/overview", "/funnel", "/cohorts", "/products", "/channels", "/experiments/checkout_test",
    "/metadata", "/quality", "/health/ready", "/overview?device=phone", "/quality?x=1", "/does-not-exist",
])
def test_every_response_has_source_and_metric_version(client, path):
    body = client.get(API + path).json()
    assert body["source"] == config.SOURCE
    assert body["metric_version"] == config.METRIC_VERSION


def test_metric_version_matches_docs():
    text = (config.REPO_ROOT / "docs" / "metric-definitions.md").read_text(encoding="utf-8")
    assert re.search(r"\*\*metric_version: ([\d.]+)\*\*", text).group(1) == config.METRIC_VERSION


def test_metadata(client, wh):
    body = get_ok(client, "/metadata")
    start, end = wh.sql("select min(session_date)::varchar, max(session_date)::varchar from fct_sessions").fetchone()
    assert (body["coverage_start"], body["coverage_end"]) == (start, end)
    assert body["allowed_values"]["devices"] == ["desktop", "mobile", "tablet"]
    assert "revenue" in body["allowed_values"]["product_sort"]
    assert body["last_refresh"]


def test_experiment_stub_says_phase_6(client):
    body = get_ok(client, "/experiments/checkout_test")
    assert body["status"] == "not_available" and "Phase 6" in body["message"]


def test_cors_only_for_vite_dev_server(client):
    preflight = {"Access-Control-Request-Method": "GET"}
    ok = client.options(API + "/overview", headers={"Origin": "http://localhost:5173", **preflight})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    other = client.options(API + "/overview", headers={"Origin": "http://evil.example", **preflight})
    assert "access-control-allow-origin" not in other.headers


def test_docs_list_every_endpoint(client):
    paths = client.get("/openapi.json").json()["paths"]
    expected = ["overview", "funnel", "cohorts", "products", "channels", "experiments/{experiment_id}",
                "metadata", "quality", "health/ready"]
    assert sorted(paths) == sorted(f"{API}/{p}" for p in expected)
    for p in paths.values():
        assert p["get"]["summary"] and p["get"]["description"]
    assert client.get("/docs").status_code == 200


def test_old_or_empty_warehouse_returns_503(client, monkeypatch, tmp_path):
    path = tmp_path / "old.duckdb"
    con = duckdb.connect(str(path))
    con.execute("create table mart_daily_performance (x int)")  # table exists, columns don't
    con.close()
    monkeypatch.setattr(config, "WAREHOUSE_PATH", path)
    assert client.get(API + "/overview").status_code == 503

    path = tmp_path / "empty.duckdb"
    con = duckdb.connect(str(path))
    con.execute("create table mart_daily_performance (report_date date, device_category varchar, channel varchar)")
    con.close()
    monkeypatch.setattr(config, "WAREHOUSE_PATH", path)
    r = client.get(API + "/metadata")
    assert r.status_code == 503 and "no data" in r.json()["message"]


def test_unexpected_error_still_has_envelope(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from app.main import app

    bad = tmp_path / "manifest.json"
    bad.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(config, "MANIFEST_PATH", bad)
    r = TestClient(app, raise_server_exceptions=False).get(API + "/metadata")
    assert r.status_code == 500
    assert r.json()["source"] == config.SOURCE and r.json()["metric_version"] == config.METRIC_VERSION
