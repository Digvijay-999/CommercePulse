"""Response shapes. Every response model extends Envelope, so every answer carries source + metric_version.
Rates are null (not 0) when their denominator is 0."""

from datetime import date

from pydantic import BaseModel, Field

from app.filters import Filters, ProductFilters, ProductSort


class Envelope(BaseModel):
    source: str = Field(description="Data source of this warehouse.", examples=["synthetic"])
    metric_version: str = Field(description="Version of docs/metric-definitions.md.", examples=["1.2.0"])


class Kpis(BaseModel):
    sessions: int = Field(examples=[19874])
    users: int = Field(description="count(distinct user_id) on fct_sessions, same filters.", examples=[9120])
    orders: int = Field(examples=[1012])
    revenue: float = Field(description="Order revenue, rounded to 2 decimals.", examples=[73421.55])
    average_order_value: float | None = Field(description="revenue / orders, 2 decimals.", examples=[72.55])
    session_conversion_rate: float | None = Field(description="converted / sessions, 4 decimals.", examples=[0.0498])


class DailyPoint(BaseModel):
    report_date: date
    sessions: int
    orders: int
    revenue: float
    average_order_value: float | None
    session_conversion_rate: float | None


class Overview(Envelope):
    filters: Filters
    kpis: Kpis
    daily_trend: list[DailyPoint] = Field(description="One point per day in the range; days without data are 0.")


class FunnelStep(BaseModel):
    step: str = Field(examples=["add_to_cart"])
    sessions_reached: int = Field(examples=[4210])
    rate_of_sessions: float | None = Field(description="sessions_reached / all sessions.", examples=[0.2118])
    rate_from_previous_step: float | None = Field(
        description="sessions_reached / sessions that reached the previous step (null for the first step).",
        examples=[0.4523],
    )


class Funnel(Envelope):
    filters: Filters
    sessions: int
    steps: list[FunnelStep]


class CohortCell(BaseModel):
    cohort_month: date = Field(examples=["2026-05-01"])
    month_number: int = Field(examples=[1])
    cohort_users: int = Field(examples=[812])
    is_complete: bool = Field(description="False: month not fully in the data yet. Show as incomplete, not 0%.")
    repeat_buyers: int | None = Field(description="Null when is_complete is false.", examples=[64])
    repeat_rate: float | None = Field(
        description="repeat_buyers / cohort_users; null when incomplete.", examples=[0.0788]
    )


class Cohorts(Envelope):
    filters: Filters
    cells: list[CohortCell]


class Product(BaseModel):
    item_id: str = Field(examples=["prd_0001"])
    item_name: str
    item_category: str = Field(examples=["Books"])
    units_sold: int
    revenue: float = Field(description="Item revenue of purchased items, 2 decimals.")


class Products(Envelope):
    filters: ProductFilters
    page: int
    page_size: int
    total_items: int
    total_pages: int
    sort: ProductSort
    order: str
    items: list[Product]


class Channel(BaseModel):
    channel: str = Field(examples=["Organic Search"])
    sessions: int
    orders: int
    revenue: float
    session_conversion_rate: float | None
    average_order_value: float | None


class Channels(Envelope):
    filters: Filters
    channels: list[Channel]


class ExperimentArm(BaseModel):
    variant: str = Field(examples=["control"])
    users: int = Field(description="Users assigned to this arm.", examples=[9965])
    conversions: int = Field(description="Users with at least one purchase after assignment.", examples=[969])
    conversion_rate: float | None = Field(description="conversions / users, 4 decimals.", examples=[0.0972])


class ConfidenceInterval(BaseModel):
    level: float = Field(examples=[0.95])
    lower: float | None = Field(
        description="Lower end for the absolute lift (rate units), 4 decimals.", examples=[0.0157]
    )
    upper: float | None = Field(
        description="Upper end for the absolute lift (rate units), 4 decimals.", examples=[0.033]
    )


class SampleRatio(BaseModel):
    control_share: float = Field(description="control users / all users, 4 decimals.", examples=[0.4983])
    z: float = Field(description="(control_users - n/2) / sqrt(n/4), 2 decimals.", examples=[-0.49])
    ok: bool = Field(description="abs(z) <= 3.29 (p >= 0.001): the arms are about 50/50.")


class ExperimentMethod(BaseModel):
    name: str
    confidence_level: float = Field(examples=[0.95])
    formula: str
    assumptions: list[str]
    p_value: str = Field(description="Why no p-value is reported.")
    data: str = Field(description="Where the data comes from.")


class Experiment(Envelope):
    experiment_id: str = Field(examples=["checkout_button_test"])
    synthetic_demonstration: bool = Field(description="Always true: generated data, not real customers.")
    arms: list[ExperimentArm] = Field(description="Control first, then treatment.")
    absolute_lift: float | None = Field(description="treatment rate - control rate, 4 decimals.", examples=[0.0243])
    relative_lift: float | None = Field(description="absolute_lift / control rate, 4 decimals.", examples=[0.2502])
    standard_error: float | None = Field(
        description="Standard error of the absolute lift, 6 decimals.", examples=[0.00441]
    )
    confidence_interval: ConfidenceInterval
    sample_ratio: SampleRatio
    method: ExperimentMethod


class AllowedValues(BaseModel):
    devices: list[str] = Field(examples=[["desktop", "mobile", "tablet"]])
    channels: list[str] = Field(examples=[["Direct", "Email", "Organic Search"]])
    categories: list[str] = Field(examples=[["Apparel", "Books"]])
    product_sort: list[str] = Field(examples=[["revenue", "units_sold"]])


class Metadata(Envelope):
    coverage_start: date = Field(examples=["2026-05-01"])
    coverage_end: date = Field(examples=["2026-10-27"])
    last_refresh: str | None = Field(
        description="generated_at (or imported_at) from the source's manifest.json.",
        examples=["2026-11-28T21:23:16+00:00"],
    )
    seed: int | None = Field(description="Generator seed (synthetic only).", examples=[20261124])
    allowed_values: AllowedValues


class QualityCheck(BaseModel):
    check_name: str = Field(examples=["duplicate_event_id"])
    check_type: str = Field(description="'structural' (our pipeline) or 'tolerated' (source quirk).")
    severity: str = Field(description="'error' for structural checks, 'warn' for tolerated ones.")
    rows_affected: int = Field(examples=[25])
    revenue_affected: float | None = Field(description="Purchase revenue on the affected rows, where meaningful.")
    expected_count: int | None = Field(
        description="0 for structural, the planted count for tolerated, null if unknown."
    )
    status: str = Field(description="'pass', 'warn' or 'fail'.", examples=["warn"])
    description: str


class Quality(Envelope):
    checks: list[QualityCheck]


class Health(Envelope):
    status: str = Field(examples=["ready"])
