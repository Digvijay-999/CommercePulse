"""The 9 endpoints. Rules (docs/metric-definitions.md, "How the API must aggregate"):
sum counts and money first, divide last; users only via count(distinct user_id) on fct_sessions.

SQL safety: every SQL string below is fixed text. Request values only travel as bound parameters ($start, $device,
...). The only text we build is ORDER BY, and it comes from the fixed dicts SORT_SQL / ORDER_SQL, never the request."""

import json
from typing import Annotated

import duckdb
from fastapi import APIRouter, Depends, HTTPException, Path, Request
from fastapi.exceptions import RequestValidationError

from app import config, schemas
from app.db import get_db
from app.filters import Filters, ProductFilters, ProductSort, filters, product_filters, warehouse_facts

router = APIRouter()
DB = Annotated[duckdb.DuckDBPyConnection, Depends(get_db)]

# Device and channel filters: "no filter" when the parameter is null.
DIMS = "($device is null or device_category = $device) and ($channel is null or channel = $channel)"

SORT_SQL = {
    ProductSort.revenue: "revenue",
    ProductSort.units_sold: "units_sold",
    ProductSort.item_name: "item_name",
    ProductSort.item_id: "item_id",
    ProductSort.item_category: "item_category",
}
ORDER_SQL = {"asc": "asc", "desc": "desc"}


def envelope(**body) -> dict:
    return {"source": config.SOURCE, "metric_version": config.METRIC_VERSION, **body}


def params(f: Filters) -> dict:
    return {"start": f.start_date, "end": f.end_date, "device": f.device, "channel": f.channel}


def no_params(request: Request) -> None:
    """422 for any query parameter, like the filter models' extra="forbid" (for endpoints that take none)."""
    errors = [
        {"type": "extra_forbidden", "loc": ("query", k), "msg": "Extra inputs are not permitted", "input": v}
        for k, v in request.query_params.items()
    ]
    if errors:
        raise RequestValidationError(errors)


def rows(con: duckdb.DuckDBPyConnection, sql: str, values: dict) -> list[dict]:
    cur = con.execute(sql, values)
    names = [d[0] for d in cur.description]
    return [dict(zip(names, r, strict=True)) for r in cur.fetchall()]


@router.get("/overview", response_model=schemas.Overview, summary="KPI cards + daily trend")
def overview(con: DB, f: Annotated[Filters, Depends(filters)]):
    """Sessions, users, orders, revenue, AOV and session conversion rate for the filters, plus one point per day.
    Sessions count on the session date, orders and revenue on the order date (`mart_daily_performance`)."""
    p = params(f)
    (kpis,) = rows(
        con,
        f"""
        select coalesce(sum(sessions), 0)::bigint                                   as sessions,
               coalesce(sum(orders), 0)::bigint                                     as orders,
               round(coalesce(sum(revenue), 0), 2)::double                          as revenue,
               round(sum(revenue) / nullif(sum(orders), 0), 2)::double              as average_order_value,
               round(sum(converted_sessions) / nullif(sum(sessions), 0), 4)::double as session_conversion_rate
        from mart_daily_performance
        where report_date between $start and $end and {DIMS}
        """,
        p,
    )
    (kpis["users"],) = con.execute(
        f"select count(distinct user_id) from fct_sessions where session_date between $start and $end and {DIMS}", p
    ).fetchone()
    trend = rows(
        con,
        f"""
        with days as (
            select unnest(generate_series($start::date, $end::date, interval 1 day))::date as report_date
        ),
        daily as (
            select report_date, sum(sessions) as s, sum(converted_sessions) as c, sum(orders) as o, sum(revenue) as r
            from mart_daily_performance
            where report_date between $start and $end and {DIMS}
            group by report_date
        )
        select report_date,
               coalesce(s, 0)::bigint                  as sessions,
               coalesce(o, 0)::bigint                  as orders,
               round(coalesce(r, 0), 2)::double        as revenue,
               round(r / nullif(o, 0), 2)::double      as average_order_value,
               round(c / nullif(s, 0), 4)::double      as session_conversion_rate
        from days left join daily using (report_date)
        order by report_date
        """,
        p,
    )
    return envelope(filters=f, kpis=kpis, daily_trend=trend)


@router.get("/funnel", response_model=schemas.Funnel, summary="Funnel steps and step rates")
def funnel(con: DB, f: Annotated[Filters, Depends(filters)]):
    """Sessions reaching view_item -> add_to_cart -> begin_checkout -> purchase in strict time order (`mart_funnel`,
    by session date). Rates: share of all sessions, and share of the previous step."""
    (r,) = rows(
        con,
        f"""
        select coalesce(sum(sessions), 0)::bigint         as sessions,
               coalesce(sum(reached_view), 0)::bigint     as view,
               coalesce(sum(reached_cart), 0)::bigint     as cart,
               coalesce(sum(reached_checkout), 0)::bigint as checkout,
               coalesce(sum(reached_purchase), 0)::bigint as purchase,
               round(sum(reached_view)     / nullif(sum(sessions), 0), 4)::double         as view_rate,
               round(sum(reached_cart)     / nullif(sum(sessions), 0), 4)::double         as cart_rate,
               round(sum(reached_checkout) / nullif(sum(sessions), 0), 4)::double         as checkout_rate,
               round(sum(reached_purchase) / nullif(sum(sessions), 0), 4)::double         as purchase_rate,
               round(sum(reached_cart)     / nullif(sum(reached_view), 0), 4)::double     as cart_from_prev,
               round(sum(reached_checkout) / nullif(sum(reached_cart), 0), 4)::double     as checkout_from_prev,
               round(sum(reached_purchase) / nullif(sum(reached_checkout), 0), 4)::double as purchase_from_prev
        from mart_funnel
        where session_date between $start and $end and {DIMS}
        """,
        params(f),
    )
    steps = [
        {
            "step": event,
            "sessions_reached": r[key],
            "rate_of_sessions": r[f"{key}_rate"],
            "rate_from_previous_step": r.get(f"{key}_from_prev"),
        }
        for event, key in [
            ("view_item", "view"),
            ("add_to_cart", "cart"),
            ("begin_checkout", "checkout"),
            ("purchase", "purchase"),
        ]
    ]
    return envelope(filters=f, sessions=r["sessions"], steps=steps)


@router.get("/cohorts", response_model=schemas.Cohorts, summary="Purchase cohort matrix with completeness flags")
def cohorts(con: DB, f: Annotated[Filters, Depends(filters)]):
    """One cell per cohort month x month number (`mart_purchase_cohorts`). Cohorts whose month overlaps the date range
    are included; device and channel are those of the buyer's first order. Incomplete cells have
    `repeat_buyers` and `repeat_rate` = null, never 0."""
    cells = rows(
        con,
        f"""
        select cohort_month,
               month_number,
               sum(cohort_users)::bigint as cohort_users,
               bool_and(is_complete)     as is_complete,
               case when bool_and(is_complete) then sum(repeat_buyers) end::bigint as repeat_buyers,
               case when bool_and(is_complete)
                    then round(sum(repeat_buyers) / nullif(sum(cohort_users), 0), 4) end::double as repeat_rate
        from mart_purchase_cohorts
        where cohort_month between date_trunc('month', $start) and $end and {DIMS}
        group by cohort_month, month_number
        order by cohort_month, month_number
        """,
        params(f),
    )
    return envelope(filters=f, cells=cells)


@router.get("/products", response_model=schemas.Products, summary="Product table (paginated, whitelisted sort)")
def products(con: DB, f: Annotated[ProductFilters, Depends(product_filters)]):
    """Units sold and item revenue per product (`mart_product_performance`, by order date). `sort` only accepts the
    listed fields; ties are broken by item_id so pages never overlap."""
    p = params(f) | {"category": f.category}
    where = f"order_date between $start and $end and {DIMS} and ($category is null or item_category = $category)"
    (total,) = con.execute(f"select count(distinct item_id) from mart_product_performance where {where}", p).fetchone()
    items = rows(
        con,
        f"""
        select item_id,
               arg_max(item_name, order_date)     as item_name,
               arg_max(item_category, order_date) as item_category,
               sum(units_sold)::bigint            as units_sold,
               round(sum(item_revenue), 2)::double as revenue
        from mart_product_performance
        where {where}
        group by item_id
        order by {SORT_SQL[f.sort]} {ORDER_SQL[f.order]}, item_id
        limit $limit offset $offset
        """,
        p | {"limit": f.page_size, "offset": (f.page - 1) * f.page_size},
    )
    return envelope(
        filters=f,
        page=f.page,
        page_size=f.page_size,
        total_items=total,
        total_pages=(total + f.page_size - 1) // f.page_size,
        sort=f.sort,
        order=f.order,
        items=items,
    )


@router.get("/channels", response_model=schemas.Channels, summary="Channel table")
def channels(con: DB, f: Annotated[Filters, Depends(filters)]):
    """Sessions, orders, revenue, conversion and AOV per channel (simplified mapping, `mart_channel_performance`)."""
    result = rows(
        con,
        f"""
        select channel,
               sum(sessions)::bigint                                                as sessions,
               sum(orders)::bigint                                                  as orders,
               round(sum(revenue), 2)::double                                       as revenue,
               round(sum(converted_sessions) / nullif(sum(sessions), 0), 4)::double as session_conversion_rate,
               round(sum(revenue) / nullif(sum(orders), 0), 2)::double              as average_order_value
        from mart_channel_performance
        where report_date between $start and $end and {DIMS}
        group by channel
        order by revenue desc, channel
        """,
        params(f),
    )
    return envelope(filters=f, channels=result)


EXPERIMENT_METHOD = {
    "name": "Two-proportion confidence interval, normal approximation (Wald, unpooled standard error)",
    "confidence_level": 0.95,
    "formula": "absolute_lift ± 1.959964 × sqrt(p_c(1 − p_c)/n_c + p_t(1 − p_t)/n_t), "
    "p = conversions / users per arm (c = control, t = treatment)",
    "assumptions": [
        "Each user was assigned to control or treatment at random (a fair coin flip per user), independently of "
        "anything about them. That is what lets a difference be read as caused by the change.",
        "The user is the unit: converted = at least one purchase after assignment, so each user counts once.",
        "Users are independent of each other.",
        "Both arms are large enough for the normal approximation"
        " (well over 10 conversions and 10 non-conversions each).",
        "One comparison, planned in advance and read once at the end (no peeking, no stopping early).",
    ],
    "p_value": "Not reported. The 95% interval answers the same question: if it does not include 0, the difference "
    "is statistically significant at the 5% level.",
    "data": "Synthetic demonstration: generated by data_pipeline/bootstrap/generate_experiment.py with a known effect. "
    "Not real customers, and separate from the observational data on the other pages.",
}


@router.get(
    "/experiments/{experiment_id}",
    response_model=schemas.Experiment,
    summary="Synthetic A/B test results",
    dependencies=[Depends(no_params)],
)
def experiment(
    con: DB,
    experiment_id: Annotated[str, Path(pattern=r"^[a-z0-9_-]{1,64}$", examples=["checkout_button_test"])],
):
    """Conversion per arm, absolute and relative lift, and a 95% confidence interval for the absolute lift
    (`mart_experiment_results`; method in the response and in docs/metric-definitions.md). Unknown id: 404.
    Synthetic demonstration data, never mixed with the observational marts. Takes no query parameters."""
    found = rows(con, "select * from mart_experiment_results where experiment_id = $id", {"id": experiment_id})
    if not found:
        raise HTTPException(404, f"Unknown experiment {experiment_id!r}.")
    r = found[0]

    def r4(v):
        return None if v is None else round(v, 4)

    return envelope(
        experiment_id=experiment_id,
        synthetic_demonstration=True,
        arms=[
            {
                "variant": arm,
                "users": r[f"{arm}_users"],
                "conversions": r[f"{arm}_conversions"],
                "conversion_rate": r4(r[f"{arm}_conversion_rate"]),
            }
            for arm in ("control", "treatment")
        ],
        absolute_lift=r4(r["absolute_lift"]),
        relative_lift=r4(r["relative_lift"]),
        standard_error=None if r["standard_error"] is None else round(r["standard_error"], 6),
        confidence_interval={"level": r["confidence_level"], "lower": r4(r["ci_lower"]), "upper": r4(r["ci_upper"])},
        sample_ratio={
            "control_share": r4(r["control_share"]),
            "z": round(r["sample_ratio_z"], 2),
            "ok": r["sample_ratio_ok"],
        },
        method=EXPERIMENT_METHOD,
    )


@router.get(
    "/metadata",
    response_model=schemas.Metadata,
    summary="Source, coverage, last refresh, allowed filters",
    dependencies=[Depends(no_params)],
)
def metadata(con: DB):
    """What the dashboard needs before it asks for numbers: date coverage and allowed filter values (from the
    warehouse), last refresh (from manifest.json) and the metric version."""
    facts = warehouse_facts(con)
    manifest = json.loads(config.MANIFEST_PATH.read_text(encoding="utf-8")) if config.MANIFEST_PATH.exists() else {}
    return envelope(
        coverage_start=facts["start"],
        coverage_end=facts["end"],
        last_refresh=manifest.get("generated_at") or manifest.get("imported_at"),
        seed=manifest.get("seed"),
        allowed_values={
            "devices": facts["devices"],
            "channels": facts["channels"],
            "categories": facts["categories"],
            "product_sort": [s.value for s in ProductSort],
        },
    )


@router.get(
    "/quality",
    response_model=schemas.Quality,
    summary="Data quality checks (quality_summary)",
    dependencies=[Depends(no_params)],
)
def quality(con: DB):
    """One row per check in `quality_summary`. structural = a bug in our pipeline (severity error, expected 0);
    tolerated = a known quirk of the source data, e.g. the planted invalid rows (severity warn). status 'fail' means
    rows_affected differs from a known expected_count. Takes no parameters."""
    checks = rows(
        con,
        """
        select check_name, check_type, severity, rows_affected,
               revenue_affected::double as revenue_affected, expected_count, status, description
        from quality_summary
        order by check_type, check_name
        """,
        {},
    )
    return envelope(checks=checks)


@router.get(
    "/health/ready", response_model=schemas.Health, summary="Readiness check", dependencies=[Depends(no_params)]
)
def ready(con: DB):
    """200 when the warehouse opens read-only and its marts can be queried, otherwise 503."""
    con.execute("select 1 from mart_daily_performance limit 1").fetchall()
    return envelope(status="ready")
