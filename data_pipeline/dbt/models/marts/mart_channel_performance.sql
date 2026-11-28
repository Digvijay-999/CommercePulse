-- One row per report_date x device_category x traffic_source x traffic_medium (channel is fixed by
-- source + medium, so it adds no extra rows). The finest grain of the performance marts:
-- mart_daily_performance is this table summed up.
-- Sessions and converted_sessions count on the session's date; orders and revenue on the order's date.
-- Every column here is additive (each session and each order sits in exactly one row), so the API
-- sums them first and computes rates after summing. No ratios and no distinct-user counts are stored.
with sessions as (
    select
        session_date as report_date,
        device_category,
        traffic_source,
        traffic_medium,
        channel,
        count(*)                              as sessions,
        count(*) filter (where has_purchase)  as converted_sessions
    from {{ ref('fct_sessions') }}
    group by all
),

orders as (
    select
        order_date as report_date,
        device_category,
        traffic_source,
        traffic_medium,
        channel,
        count(*)              as orders,
        sum(purchase_revenue) as revenue
    from {{ ref('fct_orders') }}
    group by all
)

-- Full outer join: a row can have orders but no sessions (a session that starts at 23:59 and buys
-- at 00:01), or sessions but no orders.
select
    coalesce(s.report_date, o.report_date)          as report_date,
    coalesce(s.device_category, o.device_category)  as device_category,
    coalesce(s.channel, o.channel)                  as channel,
    coalesce(s.traffic_source, o.traffic_source)    as traffic_source,
    coalesce(s.traffic_medium, o.traffic_medium)    as traffic_medium,
    coalesce(s.sessions, 0)                         as sessions,
    coalesce(s.converted_sessions, 0)               as converted_sessions,
    coalesce(o.orders, 0)                           as orders,
    coalesce(o.revenue, 0)                          as revenue
from sessions as s
full outer join orders as o
    on  o.report_date = s.report_date
    and o.device_category = s.device_category
    and o.channel = s.channel
    -- "is not distinct from" treats two nulls as equal (a missing source or medium is still a group)
    and o.traffic_source is not distinct from s.traffic_source
    and o.traffic_medium is not distinct from s.traffic_medium
