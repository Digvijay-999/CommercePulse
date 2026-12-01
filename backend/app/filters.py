"""Shared query filters. Step 1: Pydantic checks types and shapes (bad date, page_size > 100, unknown sort, unknown
parameter). Step 2: `check_against_warehouse` checks the values the data decides (date coverage, allowed
devices/channels/categories). Both steps answer 422 in the same format."""

from datetime import date
from enum import StrEnum
from typing import Annotated, Literal

import duckdb
from fastapi import Depends, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.db import get_db


class Filters(BaseModel):
    """Filters every metric endpoint accepts. Unknown parameters are rejected (extra="forbid")."""

    model_config = ConfigDict(extra="forbid")

    start_date: date | None = Field(
        None, description="First day, inclusive (YYYY-MM-DD). Default: first day of data.", examples=["2026-06-01"]
    )
    end_date: date | None = Field(
        None, description="Last day, inclusive (YYYY-MM-DD). Default: last day of data.", examples=["2026-06-30"]
    )
    device: str | None = Field(None, max_length=50, description="Device category. See /metadata.", examples=["mobile"])
    channel: str | None = Field(None, max_length=50, description="Channel. See /metadata.", examples=["Organic Search"])

    @model_validator(mode="after")
    def start_not_after_end(self):
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError(f"start_date ({self.start_date}) must be on or before end_date ({self.end_date})")
        return self


class ProductSort(StrEnum):
    revenue = "revenue"
    units_sold = "units_sold"
    item_name = "item_name"
    item_id = "item_id"
    item_category = "item_category"


class ProductFilters(Filters):
    """Filters for /products: the shared ones plus category, pagination and sorting."""

    category: str | None = Field(
        None, max_length=100, description="Product category. See /metadata.", examples=["Books"]
    )
    # le: keeps (page - 1) * page_size far below DuckDB's 64-bit OFFSET limit
    page: int = Field(1, ge=1, le=100_000, description="Page number, starting at 1.", examples=[1])
    page_size: int = Field(25, ge=1, le=100, description="Rows per page (1 to 100).", examples=[25])
    sort: ProductSort = Field(ProductSort.revenue, description="Column to sort by (fixed list).", examples=["revenue"])
    order: Literal["asc", "desc"] = Field("desc", description="Sort direction.", examples=["desc"])


def warehouse_facts(con: duckdb.DuckDBPyConnection) -> dict:
    """Date coverage and allowed filter values, straight from the warehouse (never hard-coded)."""
    start, end, devices, channels = con.sql(
        """
        select min(report_date), max(report_date),
               list(distinct device_category order by device_category) filter (where device_category is not null),
               list(distinct channel order by channel) filter (where channel is not null)
        from mart_daily_performance
        """
    ).fetchone()
    if start is None:
        raise HTTPException(503, "Warehouse has no data (mart_daily_performance is empty). Run: uv run poe refresh")
    (categories,) = con.sql(
        """select coalesce(list(distinct item_category order by item_category)
                           filter (where item_category is not null), [])
           from mart_product_performance"""
    ).fetchone()
    return {"start": start, "end": end, "devices": devices, "channels": channels, "categories": categories}


def check_against_warehouse(f: Filters, con: duckdb.DuckDBPyConnection) -> Filters:
    """422 for values the data doesn't have; fill missing dates with the full coverage."""
    facts = warehouse_facts(con)
    errors = []

    def error(field: str, value, msg: str):
        errors.append({"type": "value_error", "loc": ("query", field), "msg": msg, "input": value})

    for field in ("start_date", "end_date"):
        value = getattr(f, field)
        if value is not None and not facts["start"] <= value <= facts["end"]:
            error(field, str(value), f"must be inside the data coverage {facts['start']} to {facts['end']}")
    allowed = [("device", "devices"), ("channel", "channels")]
    if isinstance(f, ProductFilters):
        allowed.append(("category", "categories"))
    for field, key in allowed:
        value = getattr(f, field)
        if value is not None and value not in facts[key]:
            error(field, value, f"{value!r} is not allowed. Allowed: {', '.join(facts[key])}")
    if errors:
        raise RequestValidationError(errors)
    return f.model_copy(update={"start_date": f.start_date or facts["start"], "end_date": f.end_date or facts["end"]})


def filters(f: Annotated[Filters, Query()], con=Depends(get_db)) -> Filters:
    return check_against_warehouse(f, con)


def product_filters(f: Annotated[ProductFilters, Query()], con=Depends(get_db)) -> ProductFilters:
    return check_against_warehouse(f, con)
