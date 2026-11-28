# Metric definitions

**metric_version: 1.0.0**

Every number CommercePulse shows is defined here: what it means in plain English, which table and
grain it comes from, example SQL and the edge cases. The list follows
[project-brief.md](project-brief.md) section 6. The API (later phase) returns this `metric_version`
with every response.

Versioning: **major** (2.0.0) when a definition changes existing numbers, **minor** (1.1.0) when a
metric is added, **patch** (1.0.1) when only the wording changes.

## The tables metrics come from

All live in `data/warehouse/<source>.duckdb`, built by `uv run poe build`.

| Table | Grain (one row per …) | Used for |
|---|---|---|
| `fct_sessions` | session = unique `(user_id, session_id)` pair | Sessions, Users, Session conversion rate, Channel performance |
| `fct_orders` | order (`order_id`) | Orders, Revenue, AOV, Purchase cohorts, Channel performance |
| `fct_order_items` | item in an order (`order_id`, `item_index`) | Product revenue |
| `int_session_events` | kept event (deduplicated, usable session, known event name) | Funnel step rates |

Rows that are not usable (duplicate copies, missing ids, unknown event names) never reach these
tables. Each one is counted in `int_events_flagged.row_status`, so nothing disappears silently:

```sql
select row_status, count(*) as event_rows
from int_events_flagged
group by row_status
order by event_rows desc;
```

## The one rule about revenue

**Order revenue and item revenue are never added together.**

- *Order revenue* is `fct_orders.purchase_revenue`: one value per order.
- *Item revenue* is `fct_order_items.item_revenue`: one value per item.

For every order they are equal (a dbt test checks it), so adding both would count the money twice.
And never join `fct_order_items` to `fct_orders` and then sum `purchase_revenue`: an order with 3
items appears 3 times after that join, so its revenue would be counted 3 times. Revenue totals come
from `fct_orders`; per-product totals come from `fct_order_items`.

## Sessions

**Definition:** the number of distinct valid `(user_id, session_id)` pairs.

**Source:** `fct_sessions`, one row per session, so it's a plain row count.

```sql
select count(*) as sessions
from fct_sessions;
```

**Edge cases**
- Events without a `user_id` or `session_id` can't belong to a session. They are excluded and
  counted as `missing_user_id` / `missing_session_id` in `int_events_flagged`. Their session still
  counts through its other events.
- The same `session_id` under two different users counts as two sessions. A session is the *pair*.
- A session that crosses midnight is counted once, on the date it started (`session_date`).

## Users

**Definition:** the number of distinct `user_id` values that have at least one valid session.

**Source:** `fct_sessions` (one row per session, so a user with 3 sessions appears 3 times: use
`distinct`).

```sql
select count(distinct user_id) as users
from fct_sessions;
```

**Edge cases**
- Users are visitors, not customers. Use `count(distinct user_id) from fct_orders` for buyers.
- A user whose only events were excluded (for example all without a session id) is not counted.
- `user_id` is pseudonymous: one person on two devices can look like two users.

## Orders

**Definition:** the number of distinct orders. An order is identified by its `transaction_id`. A
purchase event without a `transaction_id` still is an order with real revenue, so it gets the
documented fallback id `fallback_<event_id>` and `is_fallback_order_id = true`.

**Source:** `fct_orders`, one row per order (`order_id` is tested unique and not null).

```sql
select
    count(*)                                          as orders,
    count(*) filter (where is_fallback_order_id)      as orders_with_fallback_id
from fct_orders;
```

**Edge cases**
- Duplicate purchase events (same `event_id` sent twice) are removed before orders are built, so
  they never create a second order.
- If two *different* purchase events share one `transaction_id`, it is still one order: the first
  event (by time) is kept and `purchase_event_count` shows how many there were.
- A purchase event without a `session_id` is excluded (counted as `missing_session_id`), so every
  order belongs to a session. The synthetic data has none.

## Revenue

**Definition:** the sum of order-level `purchase_revenue`, one value per order.

**Source:** `fct_orders`, one row per order.

```sql
select sum(purchase_revenue) as revenue
from fct_orders;
```

**Edge cases**
- Never sum `item_revenue` together with `purchase_revenue` (see the rule above).
- Fallback-id orders are real orders: their revenue counts.
- A purchase without a `user_id` or `session_id` is **not** in Revenue: it is excluded with the
  other unusable events and only shows up as `missing_*` in `int_events_flagged`. The synthetic data
  has none. Phase 3's quality report should show any such revenue explicitly.
- Revenue is in the event's `currency`. The synthetic data is all `USD`. Mixing currencies would
  need a conversion first, which we don't do (yet).
- Filter by `order_date` (when the purchase happened), not by session date.

## Average order value (AOV)

**Definition:** Revenue ÷ Orders.

**Source:** `fct_orders`, one row per order.

```sql
select round(sum(purchase_revenue) / nullif(count(*), 0), 2) as average_order_value
from fct_orders;
```

**Edge cases**
- No orders in the filter → AOV is empty (null), not 0. `nullif(count(*), 0)` avoids dividing by zero.
- Compute it from the totals (sum ÷ count) for the whole filter. Averaging daily AOVs gives a
  different, wrong number.

## Session conversion rate

**Definition:** sessions with at least one purchase ÷ all sessions.

**Source:** `fct_sessions`, one row per session (`has_purchase` flag).

```sql
select
    count(*) filter (where has_purchase)                                   as converted_sessions,
    count(*)                                                               as sessions,
    round(count(*) filter (where has_purchase) / nullif(count(*), 0), 4)   as session_conversion_rate
from fct_sessions;
```

**Edge cases**
- A session with two purchases counts once (it converted or it didn't).
- `has_purchase` means "a purchase event happened in this session". It does not check the funnel
  order. That's what funnel step rates are for.
- Daily rates use `session_date`. A session that starts at 23:59 and buys at 00:01 counts on the
  first day, while the order counts on the second.

## Funnel step rates

**Definition:** the share of sessions reaching each step **in strict timestamp order** within the
same session: `view_item` → `add_to_cart` → `begin_checkout` → `purchase`. A step only counts if it
happens strictly *after* the previous step was reached.

**Source:** `int_session_events` (one row per kept event) for the timestamps, `fct_sessions` for
the session count. Phase 3 turns this into its own funnel table. The simple `reached_*` flags in
`fct_sessions` do **not** check the order.

```sql
-- Each step looks for the first matching event AFTER the previous step's time.
with viewed as (
    select user_id, session_id, min(event_timestamp) as reached_at
    from int_session_events
    where event_name = 'view_item'
    group by user_id, session_id
),
carted as (
    select e.user_id, e.session_id, min(e.event_timestamp) as reached_at
    from int_session_events as e
    inner join viewed as prev using (user_id, session_id)
    where e.event_name = 'add_to_cart' and e.event_timestamp > prev.reached_at
    group by e.user_id, e.session_id
),
checked_out as (
    select e.user_id, e.session_id, min(e.event_timestamp) as reached_at
    from int_session_events as e
    inner join carted as prev using (user_id, session_id)
    where e.event_name = 'begin_checkout' and e.event_timestamp > prev.reached_at
    group by e.user_id, e.session_id
),
purchased as (
    select e.user_id, e.session_id, min(e.event_timestamp) as reached_at
    from int_session_events as e
    inner join checked_out as prev using (user_id, session_id)
    where e.event_name = 'purchase' and e.event_timestamp > prev.reached_at
    group by e.user_id, e.session_id
)
select
    count(*)                                         as sessions,
    count(viewed.reached_at)                         as reached_view,
    count(carted.reached_at)                         as reached_cart,
    count(checked_out.reached_at)                    as reached_checkout,
    count(purchased.reached_at)                      as reached_purchase,
    round(count(viewed.reached_at) / count(*), 4)        as view_rate,
    round(count(carted.reached_at) / count(*), 4)        as cart_rate,
    round(count(checked_out.reached_at) / count(*), 4)   as checkout_rate,
    round(count(purchased.reached_at) / count(*), 4)     as purchase_rate
from fct_sessions as s
left join viewed      using (user_id, session_id)
left join carted      using (user_id, session_id)
left join checked_out using (user_id, session_id)
left join purchased   using (user_id, session_id);
```

**Edge cases**
- A session with `begin_checkout` *before* `add_to_cart` does not advance past the cart step.
- Two events with exactly the same timestamp are not "in order": the later step must be strictly
  later.
- Rates are shares of **all** sessions. For step-to-step conversion, divide a step by the step
  before it (for example `reached_cart / reached_view`).
- Each step is reached at most once per session, however many times the event repeats.

## Purchase cohorts

**Definition:** users are grouped by the month of their **first** order (their cohort). For month
1, 2, 3 after that month, we show the share of the cohort that ordered again in that month. A month
that isn't fully inside the data yet is **flagged as incomplete and gets no rate**. It is never
shown as 0%.

**Source:** `fct_orders` (one row per order) for buyers and order dates; the last event date in
`int_session_events` marks the end of the data.

```sql
with first_purchase as (
    select user_id, cast(date_trunc('month', min(order_date)) as date) as cohort_month
    from fct_orders
    group by user_id
),
purchase_months as (
    -- distinct: a user with 2 orders in one month counts once for that month
    select distinct
        o.user_id,
        f.cohort_month,
        datediff('month', f.cohort_month, date_trunc('month', o.order_date)) as month_number
    from fct_orders as o
    inner join first_purchase as f using (user_id)
),
grid as (
    -- every cohort x month 1..3, so months with no repeat buyers still appear
    select f.cohort_month, m.month_number, count(*) as cohort_users
    from first_purchase as f
    cross join range(1, 4) as m(month_number)
    group by f.cohort_month, m.month_number
),
cells as (
    select
        g.cohort_month,
        g.month_number,
        g.cohort_users,
        count(p.user_id) as repeat_buyers,
        -- complete only if the LAST day of that month is inside the data
        (g.cohort_month + to_months(g.month_number + 1) - interval 1 day)
            <= (select max(event_date) from int_session_events) as is_complete
    from grid as g
    left join purchase_months as p
        on p.cohort_month = g.cohort_month and p.month_number = g.month_number
    group by g.cohort_month, g.month_number, g.cohort_users
)
select
    cohort_month,
    month_number,
    cohort_users,
    is_complete,
    case when is_complete then repeat_buyers end                            as repeat_buyers,
    case when is_complete then round(repeat_buyers / cohort_users, 4) end   as repeat_rate
from cells
order by cohort_month, month_number;
```

**Edge cases**
- The synthetic data covers 2026-08-01 to 2026-10-29, so **October is incomplete** (30 and 31 are
  missing). Only August's month 1 (September) is complete. Every other cell is flagged.
- Month 0 (the first-purchase month itself) is left out: everyone in a cohort bought in month 0.
- The data's end date is the last event date, a stand-in for the manifest's `end_date`. If the
  last day had no events at all, months would be flagged slightly too early (safe direction).
- A first order before the data starts can't be seen, so "first purchase" means first one
  *in the data*.

## Product revenue

**Definition:** the sum of `item_revenue` on purchase events, per product or per category.

**Source:** `fct_order_items`, one row per item in an order (only items of real, deduplicated
orders are in it).

```sql
-- Per category (swap item_category for item_id, item_name to get one row per product)
select
    item_category,
    sum(quantity)      as units_sold,
    sum(item_revenue)  as product_revenue
from fct_order_items
group by item_category
order by product_revenue desc;
```

**Edge cases**
- Only purchase items count. Items on `view_item`, `add_to_cart` and `begin_checkout` events are
  never in `fct_order_items`, which also keeps out the 15 planted negative prices (all on
  `view_item` items).
- Product revenue summed over all products equals total order revenue. That's a check, not
  something to add together.
- `item_name` can change over time for the same `item_id`. Group by `item_id` for exact totals.

## Channel performance

**Definition:** sessions, orders, revenue and session conversion rate per channel. A session's
channel comes from its traffic source and medium (taken from the session's first event), using the
simplified mapping below. An order belongs to the channel of the session it happened in.

**Source:** `fct_sessions` (one row per session) + `fct_orders` (one row per order), joined on
`(user_id, session_id)` *after* orders are summed per session, so the join can't multiply rows.

**Simplified channel mapping** (first matching rule wins):

| Rule | Channel |
|---|---|
| source `(direct)` and medium `(none)` | Direct |
| medium `organic` | Organic Search |
| medium `cpc` and source `google` or `bing` | Paid Search |
| medium `cpc` and source `facebook` or `instagram` | Paid Social |
| medium `email` | Email |
| medium `referral` | Referral |
| anything else, including a missing source or medium | Other |

```sql
with sessions as (
    select
        *,
        case
            when traffic_source = '(direct)' and traffic_medium = '(none)'            then 'Direct'
            when traffic_medium = 'organic'                                           then 'Organic Search'
            when traffic_medium = 'cpc' and traffic_source in ('google', 'bing')      then 'Paid Search'
            when traffic_medium = 'cpc' and traffic_source in ('facebook', 'instagram') then 'Paid Social'
            when traffic_medium = 'email'                                             then 'Email'
            when traffic_medium = 'referral'                                          then 'Referral'
            else 'Other'
        end as channel
    from fct_sessions
),
session_orders as (
    -- one row per session that has orders
    select user_id, session_id, count(*) as orders, sum(purchase_revenue) as revenue
    from fct_orders
    group by user_id, session_id
)
select
    s.channel,
    count(*)                                                           as sessions,
    coalesce(sum(o.orders), 0)                                         as orders,
    coalesce(sum(o.revenue), 0)                                        as revenue,
    round(count(*) filter (where s.has_purchase) / count(*), 4)        as session_conversion_rate
from sessions as s
left join session_orders as o using (user_id, session_id)
group by s.channel
order by revenue desc;
```

**Edge cases**
- The mapping is deliberately simple (no GA4 default channel grouping). Change it here first, then
  bump `metric_version`.
- Group by `traffic_source, traffic_medium` instead of `channel` to see the raw breakdown.
- Last-click within the session only: an order is never credited to an earlier visit's channel.

## Changelog

| metric_version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-11-28 | First version: all metrics from project-brief.md section 6. |
