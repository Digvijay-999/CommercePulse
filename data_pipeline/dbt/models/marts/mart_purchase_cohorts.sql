-- One row per cohort_month x month_number x device_category x channel.
-- Cohort = the month of a buyer's FIRST order; device_category and channel are those of that first
-- order, so every buyer belongs to exactly one (cohort_month, device_category, channel) group.
-- month_number 1, 2, 3... = months after the cohort month (month 0, the first-purchase month itself,
-- is left out: everyone bought then). Every cohort gets the same months (1 up to the last month with
-- data), so the matrix is a rectangle.
-- is_complete: the LAST day of that month is inside the data. Incomplete cells get repeat_buyers =
-- null, never 0, so they can never be shown as 0%.
-- cohort_users and repeat_buyers are additive over device and channel (sum, then divide).
with orders as (
    select
        user_id,
        order_date,
        device_category,
        channel,
        -- MIN() OVER: the user's first order date, written on every one of their orders
        min(order_date) over (partition by user_id) as first_order_date,
        row_number() over (partition by user_id order by ordered_at, order_id) as order_number
    from {{ ref('fct_orders') }}
),

buyers as (
    -- one row per buyer, with the device and channel of their first order
    select
        user_id,
        cast(date_trunc('month', first_order_date) as date) as cohort_month,
        device_category,
        channel
    from orders
    where order_number = 1
),

purchase_months as (
    -- distinct: a user with 2 orders in one month counts once for that month
    select distinct
        o.user_id,
        datediff('month', b.cohort_month, date_trunc('month', o.order_date)) as month_number
    from orders as o
    inner join buyers as b using (user_id)
),

data_end as (
    -- the data's last day (stand-in for the manifest end_date)
    select max(event_date) as last_date
    from {{ ref('int_session_events') }}
),

months as (
    -- 1 up to the last month that has any data, counted from the first cohort month
    select m.month_number
    from data_end
    cross join generate_series(
        1,
        datediff('month', (select min(cohort_month) from buyers), date_trunc('month', data_end.last_date))
    ) as m(month_number)
),

cells as (
    select
        b.cohort_month,
        m.month_number,
        b.device_category,
        b.channel,
        count(*)         as cohort_users,   -- purchase_months has 1 row per user and month: no fan-out
        count(p.user_id) as buyers_in_month,
        cast(b.cohort_month + to_months(m.month_number + 1) - interval 1 day as date)
            <= (select last_date from data_end) as is_complete
    from buyers as b
    cross join months as m
    left join purchase_months as p
        on p.user_id = b.user_id and p.month_number = m.month_number
    group by b.cohort_month, m.month_number, b.device_category, b.channel
)

select
    cohort_month,
    month_number,
    device_category,
    channel,
    cohort_users,
    is_complete,
    case when is_complete then buyers_in_month end as repeat_buyers
from cells
