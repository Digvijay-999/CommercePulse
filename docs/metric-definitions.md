# Metric definitions

**metric_version: 1.2.0**

Every number CommercePulse shows is defined here: what it means in plain English, which table and
grain it comes from, example SQL and the edge cases. The list follows
[project-brief.md](project-brief.md) section 6. The API (later phase) returns this `metric_version`
with every response.

Versioning: **major** (2.0.0) when a definition changes existing numbers, **minor** (1.1.0) when a
metric or rule is added, **patch** (1.0.1) when only the wording changes.

## The tables metrics come from

All live in `data/warehouse/<source>.duckdb`, built by `uv run poe build`. The API reads the
**marts**. The facts are what the marts are built from (and where distinct users are counted).

| Table | Grain (one row per …) | Used for |
|---|---|---|
| `mart_daily_performance` | date × device × channel | Sessions, Orders, Revenue, AOV, Session conversion rate (overview + daily trend) |
| `mart_channel_performance` | date × device × traffic source × traffic medium (+ channel) | Channel performance |
| `mart_funnel` | session date × device × channel | Funnel step rates |
| `mart_purchase_cohorts` | cohort month × month number × device × channel of the first order | Purchase cohorts |
| `mart_product_performance` | order date × device × channel × product | Product revenue |
| `fct_sessions` | session = unique `(user_id, session_id)` pair | **Users** (distinct counts), and the marts above |
| `fct_orders` | order (`order_id`) | the marts above |
| `fct_order_items` | item in an order (`order_id`, `item_index`) | `mart_product_performance` |
| `quality_summary` | quality check | Data quality page |
| `mart_experiment_results` | experiment | Experiment page (synthetic A/B test, a separate dataset) |

Rows that are not usable (duplicate copies, missing ids, unknown event names) never reach these
tables. Each one is counted in `int_events_flagged.row_status` and in `quality_summary`, so
nothing disappears silently.

## How the API must aggregate (read this first)

The API filters by date range, device, channel and (for products) category, so it almost always
adds up **many** mart rows. Three rules keep the numbers right:

1. **Counts and money are additive: sum them.** Sessions, converted sessions, orders, revenue,
   reached-step counts, units and item revenue are all stored so that every session, order or item
   sits in exactly one row. Summing over any filter counts each one exactly once.
2. **Rates are never stored. Sum first, divide last.** Conversion = `sum(converted_sessions) /
   sum(sessions)`, AOV = `sum(revenue) / sum(orders)`. Averaging daily rates gives a different,
   wrong number: a quiet day with 1 order would count as much as a busy day with 100.
3. **Distinct users are in no mart.** A user who visits on 3 days is in 3 daily rows. Adding the
   rows would count them 3 times. The API always computes users with `count(distinct user_id)` on
   `fct_sessions`, with the same filters (`session_date`, `device_category`, `channel`).

| Column | In | How to aggregate |
|---|---|---|
| `sessions`, `converted_sessions` | daily, channel, funnel (`sessions` only) | sum |
| `orders`, `revenue` | daily, channel | sum |
| `reached_view` … `reached_purchase` | funnel | sum |
| `cohort_users`, `repeat_buyers` | cohorts | sum over device and channel; **never** over `month_number` |
| `units_sold`, `item_revenue` | products | sum (also over products and categories) |
| users | none | `count(distinct user_id)` on `fct_sessions` |

The category filter only applies to products: a session or an order has no single category.

## The one rule about revenue

**Order revenue and item revenue are never added together.**

- *Order revenue* is `fct_orders.purchase_revenue` (one value per order), summed in the
  `revenue` column of the daily and channel marts.
- *Item revenue* is `fct_order_items.item_revenue` (one value per item), summed in
  `mart_product_performance.item_revenue`.

For every order they are equal (a dbt test checks it), so adding both would count the money twice.
And never join `fct_order_items` to `fct_orders` and then sum `purchase_revenue`: an order with 3
items appears 3 times after that join, so its revenue would be counted 3 times. The test
`assert_product_revenue_equals_order_revenue` *compares* the two totals; nothing adds them.

## Sessions

**Definition:** the number of distinct valid `(user_id, session_id)` pairs.

**Source:** `mart_daily_performance.sessions` (each session counted once, on the date it started).

```sql
select sum(sessions) as sessions
from mart_daily_performance
where report_date between '2026-06-01' and '2026-06-30' and device_category = 'mobile';
```

**Edge cases**
- Events without a `user_id` or `session_id` can't belong to a session. They are excluded and
  counted as `missing_user_id` / `missing_session_id` in `quality_summary`. Their session still
  counts through its other events.
- The same `session_id` under two different users counts as two sessions. A session is the *pair*.
- A session that crosses midnight is counted once, on the date it started (`session_date`). That's
  why sessions can be summed across days.

## Users

**Definition:** the number of distinct `user_id` values that have at least one valid session.

**Source:** `fct_sessions`, **always**. No mart has a users column (see the aggregation rules).

```sql
select count(distinct user_id) as users
from fct_sessions
where session_date between '2026-06-01' and '2026-06-30' and channel = 'Email';
```

**Edge cases**
- Users are visitors, not customers. Use `count(distinct user_id) from fct_orders` for buyers.
- A user whose only events were excluded (for example all without a session id) is not counted.
- `user_id` is pseudonymous: one person on two devices can look like two users.
- Users in June + users in July is more than users in June–July: someone who visited in both
  months is one user. Always count distinct over the whole filter.

## Orders

**Definition:** the number of distinct orders. An order is identified by its `transaction_id`. A
purchase event without a `transaction_id` still is an order with real revenue, so it gets the
documented fallback id `fallback_<event_id>` and `is_fallback_order_id = true`.

**Source:** `mart_daily_performance.orders` (counted on the order date), built from `fct_orders`
(one row per order, `order_id` tested unique and not null).

```sql
select sum(orders) as orders
from mart_daily_performance;
```

**Edge cases**
- Duplicate purchase events (same `event_id` sent twice) are removed before orders are built, so
  they never create a second order.
- If two *different* purchase events share one `transaction_id`, it is still one order: the first
  event (by time) is kept and `fct_orders.purchase_event_count` shows how many there were.
- A purchase event without a `session_id` is excluded, so every order belongs to a session. It is
  counted (with its revenue) in `quality_summary` as `purchases_dropped_missing_session_id`. The
  synthetic data has none.
- Fallback-id orders are counted in `quality_summary` as `purchase_missing_transaction_id` (10).

## Revenue

**Definition:** the sum of order-level `purchase_revenue`, one value per order.

**Source:** `mart_daily_performance.revenue` (on the order date).

```sql
select sum(revenue) as revenue
from mart_daily_performance;
```

**Edge cases**
- Never add item revenue to it (see the rule above).
- Fallback-id orders are real orders: their revenue counts.
- A purchase without a `user_id` or `session_id` is **not** in Revenue. `quality_summary`
  shows it with its revenue (`purchases_dropped_missing_session_id`, `revenue_affected`).
- Revenue is in the event's `currency`. The synthetic data is all `USD`. Mixing currencies would
  need a conversion first, which we don't do (yet).
- Filter by the order date (`report_date` in the mart), not by session date.

## Average order value (AOV)

**Definition:** Revenue ÷ Orders.

**Source:** `mart_daily_performance` (`revenue` and `orders`, summed first).

```sql
select round(sum(revenue) / nullif(sum(orders), 0), 2) as average_order_value
from mart_daily_performance;
```

**Edge cases**
- No orders in the filter → AOV is empty (null), not 0. `nullif(..., 0)` avoids dividing by zero.
- Sum first, divide last. Averaging daily AOVs gives a different, wrong number.

## Session conversion rate

**Definition:** sessions with at least one purchase ÷ all sessions.

**Source:** `mart_daily_performance` (`converted_sessions` and `sessions`, summed first).

```sql
select round(sum(converted_sessions) / nullif(sum(sessions), 0), 4) as session_conversion_rate
from mart_daily_performance;
```

**Edge cases**
- A session with two purchases counts once (it converted or it didn't).
- "Converted" means "a purchase event happened in this session". It does not check the funnel
  order. That's what funnel step rates are for, so the funnel's purchase step can be lower (see
  the next section).
- Both columns use the session's date. A session that starts at 23:59 and buys at 00:01 converts
  on the first day, while its order counts on the second.

## Funnel step rates

**Definition:** the share of sessions reaching each step **in strict timestamp order** within the
same session: `view_item` → `add_to_cart` → `begin_checkout` → `purchase`. A step counts only if it
happens strictly *after* the time the previous step was reached. Equal timestamps do not count.

**Source:** `mart_funnel` (one row per session date × device × channel). The rule lives in one
place, `int_session_funnel` (one row per session), and is pinned by the dbt unit test
`funnel_counts_steps_only_in_strict_time_order`.

```sql
select
    sum(sessions)                                                  as sessions,
    round(sum(reached_view)     / nullif(sum(sessions), 0), 4)     as view_rate,
    round(sum(reached_cart)     / nullif(sum(sessions), 0), 4)     as cart_rate,
    round(sum(reached_checkout) / nullif(sum(sessions), 0), 4)     as checkout_rate,
    round(sum(reached_purchase) / nullif(sum(sessions), 0), 4)     as purchase_rate,
    -- step to step: of the sessions that reached the previous step, how many reached this one
    round(sum(reached_cart)     / nullif(sum(reached_view), 0), 4)     as view_to_cart,
    round(sum(reached_checkout) / nullif(sum(reached_cart), 0), 4)     as cart_to_checkout,
    round(sum(reached_purchase) / nullif(sum(reached_checkout), 0), 4) as checkout_to_purchase
from mart_funnel;
```

How a step is found (from `int_session_funnel.sql`): each step looks for the first matching event
*after* the previous step's time.

```sql
carted as (
    select e.user_id, e.session_id, min(e.event_timestamp) as cart_at
    from int_session_events as e
    inner join viewed as prev using (user_id, session_id)
    where e.event_name = 'add_to_cart' and e.event_timestamp > prev.view_at
    group by e.user_id, e.session_id
)
```

**Edge cases**
- view → checkout → cart reaches view **and cart**, but not checkout or purchase: the cart is after
  the view, so it counts, but no checkout happens after the cart.
- checkout → cart → view reaches view only.
- Two events with exactly the same timestamp are not "in order": the later step must be strictly
  later.
- Each step is reached at most once per session, however many times the event repeats. An event
  *before* the previous step is ignored, a later one of the same kind can still count.
- **The purchase step can be lower than converted sessions and orders. That is correct.** A
  session whose steps happened out of order still has a real purchase, so it is a converted session
  and its order and revenue count. But it does not complete the strict funnel. The synthetic data
  plants 20 such sessions (13 with a purchase), so `sum(reached_purchase)` is 13 below
  `sum(converted_sessions)`. `quality_summary` shows the gap as the tolerated check
  `funnel_purchase_gap` (with the revenue of those orders), and `out_of_order_sessions` counts the
  20 sessions.

## Purchase cohorts

**Definition:** users are grouped by the month of their **first** order (their cohort). For month
1, 2, 3 after that month, we show the share of the cohort that ordered again in that month. A month
that isn't fully inside the data yet is **flagged as incomplete and gets no rate**. It is never
shown as 0%.

**Source:** `mart_purchase_cohorts` (one row per cohort month × month number × device × channel of
the buyer's first order). Pinned by the dbt unit tests `cohorts_incomplete_months_are_null_not_zero`
and `cohorts_month_ending_on_last_data_day_is_complete`.

```sql
select
    cohort_month,
    month_number,
    sum(cohort_users)                                                   as cohort_users,
    bool_and(is_complete)                                               as is_complete,
    sum(repeat_buyers)                                                  as repeat_buyers,   -- null when incomplete
    round(sum(repeat_buyers) / nullif(sum(cohort_users), 0), 4)         as repeat_rate      -- null when incomplete
from mart_purchase_cohorts
group by cohort_month, month_number
order by cohort_month, month_number;
```

**Edge cases**
- A cell is complete only if the **last day** of that month is inside the data (the data's last
  event date). The synthetic data covers 2026-05-01 to 2026-10-27, so **October is incomplete**.
  Every cohort (May–October) gets months 1–5. 10 cells are complete: May 1–4, June 1–3, July 1–2,
  August 1. All others are flagged.
- `repeat_buyers` is null in incomplete cells, so `sum()` and the rate are null too: never 0%.
- Month 0 (the first-purchase month itself) is left out: everyone in a cohort bought in month 0.
- Device and channel are those of the buyer's **first** order, so each buyer is in exactly one
  group and the groups can be summed. They don't follow later orders.
- `cohort_users` repeats on every `month_number` row of a group: sum it within one month number,
  never across month numbers.
- A first order before the data starts can't be seen, so "first purchase" means first one
  *in the data*.

## Product revenue

**Definition:** the sum of `item_revenue` on purchase events, per product or per category.

**Source:** `mart_product_performance` (one row per order date × device × channel × product),
built from `fct_order_items` only (items of real, deduplicated orders).

```sql
-- Per category (group by item_id, item_name instead to get one row per product)
select
    item_category,
    sum(units_sold)    as units_sold,
    sum(item_revenue)  as product_revenue
from mart_product_performance
group by item_category
order by product_revenue desc;
```

**Edge cases**
- Only purchase items count. Items on `view_item`, `add_to_cart` and `begin_checkout` events are
  never in `fct_order_items`, which also keeps out the 15 planted negative prices (all on
  `view_item` items; `quality_summary`: `negative_price`).
- Product revenue summed over all products equals total order revenue. That's a check
  (`assert_product_revenue_equals_order_revenue`, `reconcile.py`), not something to add together.
- `item_name` can change over time for the same `item_id`. Group by `item_id` for exact totals.

## Channel performance

**Definition:** sessions, orders, revenue and session conversion rate per channel. A session's
channel comes from its traffic source and medium (taken from the session's first event), using the
**simplified** mapping below. An order belongs to the channel of the session it happened in.

**Source:** `mart_channel_performance` (one row per date × device × source × medium, with its
channel). The mapping is the dbt seed `data_pipeline/dbt/seeds/channel_mapping_simplified.csv`,
applied in `fct_sessions.channel`.

**Simplified channel mapping** (an empty source in the seed means "any source"):

| Source | Medium | Channel |
|---|---|---|
| `(direct)` | `(none)` | Direct |
| any | `organic` | Organic Search |
| `google` or `bing` | `cpc` | Paid Search |
| `facebook` or `instagram` | `cpc` | Paid Social |
| any | `email` | Email |
| any | `referral` | Referral |
| anything else, including a missing source or medium | | Other |

```sql
select
    channel,
    sum(sessions)                                                     as sessions,
    sum(orders)                                                       as orders,
    sum(revenue)                                                      as revenue,
    round(sum(converted_sessions) / nullif(sum(sessions), 0), 4)      as session_conversion_rate
from mart_channel_performance
group by channel
order by revenue desc;
```

**Edge cases**
- The mapping is deliberately simple (no GA4 default channel grouping). Change it here first, then
  in the seed, then bump `metric_version`.
- Group by `traffic_source, traffic_medium` instead of `channel` to see the raw breakdown.
- Last-click within the session only: an order is never credited to an earlier visit's channel.
- Sessions count on the session date, orders and revenue on the order date (same as the daily mart).

## Experiment (synthetic A/B test)

**This is a synthetic demonstration.** The data comes from its own generator
(`data_pipeline/bootstrap/generate_experiment.py`, seed `20261201`) and its own folder (`data/raw/experiment/`). It
never touches the observational data above, and no observational mart contains it (dbt test
`assert_experiment_isolated_from_observational`, `reconcile.py` layer `experiment`).

**Setup:** experiment `checkout_button_test`. Each user is assigned to `control` (old checkout button) or `treatment`
(new button) by a fair coin flip. Because the coin decides and nothing else does, the two groups are alike in
everything except the button, so a difference in conversion can be read as **caused** by the button. That is
the only place in CommercePulse where a cause-and-effect claim is allowed. The generator plants a true effect: 10%
conversion in control, 12% in treatment.

**Source:** `mart_experiment_results` (one row per experiment), built from `int_experiment_users` (one row per
assigned user).

| Metric | Definition |
|---|---|
| Users per arm | Users assigned to the arm (`n`). |
| Conversions per arm | Users with at least one purchase **after** their assignment (`x`). A user who buys twice counts once. |
| Conversion rate per arm | `p = x / n`. |
| Absolute lift | `p_treatment − p_control`. 0.02 means 2 percentage points. |
| Relative lift | `absolute lift / p_control`. 0.2 means treatment converts 20% better than control. |
| Standard error (SE) | `sqrt(p_c(1 − p_c)/n_c + p_t(1 − p_t)/n_t)`: how much the absolute lift would typically wobble if we reran the experiment with new users. |
| 95% confidence interval | `absolute lift ± 1.959964 × SE`. 1.959964 is the 97.5th percentile of the standard normal distribution. |
| Sample ratio | `control_share = n_c / (n_c + n_t)` and `z = (n_c − n/2) / sqrt(n/4)`. OK when `|z| ≤ 3.29` (p ≥ 0.001). |

**Method:** two-proportion confidence interval with the normal approximation and the unpooled standard error (the
"Wald" interval), written out in `mart_experiment_results.sql`:

```sql
select
    treatment_conversion_rate - control_conversion_rate as absolute_lift,
    sqrt(control_conversion_rate * (1 - control_conversion_rate) / control_users
         + treatment_conversion_rate * (1 - treatment_conversion_rate) / treatment_users) as standard_error,
    absolute_lift - 1.959964 * standard_error as ci_lower,
    absolute_lift + 1.959964 * standard_error as ci_upper
from ...
```

**Assumptions:** random assignment per user; the user is the unit (each counts once); users are independent; both
arms large enough for the normal approximation (well over 10 conversions and 10 non-conversions each); one
comparison planned in advance and read once at the end (no peeking or stopping early).

**p-value:** not reported. The interval answers the same yes/no question (does it exclude 0?) and also shows how big
the effect plausibly is.

**What the 95% interval means:** the method catches the true lift in about 95 of 100 reruns of the same experiment.
It is a range of plausible values for the true lift. It does **not** mean "there is a 95% chance the true lift is in
this particular interval" (the true lift is fixed; this interval either contains it or not), and it says nothing
about other products, other times, or the observational data.

**Sample-ratio check:** if the coin is fair, the arms should be close to 50/50. A split far from 50/50 (|z| > 3.29)
usually means the assignment or the logging is broken, so the results can't be trusted. It is the structural row
`experiment_sample_ratio` in `quality_summary`, so a mismatch fails `dbt build`.

**API:** `GET /api/v1/experiments/{id}` returns the arms, lift, interval, sample ratio and the method. Rates, lifts
and interval ends are rounded to 4 decimals, the standard error to 6. Unknown id: 404.

**Edge cases**
- An arm with 0 users gives null rates and a null interval (`nullif`), never a division error.
- Purchases before the assignment would not count (none exist; dbt test `assert_experiment_events_after_assignment`).
- With a few dozen users per arm the normal approximation is poor; the default 20,000 users is far above that.

## Changelog

| metric_version | Date | Change |
|---|---|---|
| 1.2.0 | 2026-12-01 | Added the experiment metrics (synthetic A/B test): conversion per arm, absolute and relative lift, 95% two-proportion confidence interval, sample-ratio check. No existing numbers change. |
| 1.1.0 | 2026-11-29 | Metrics now come from tested marts. Added the aggregation rules (sum counts, divide after summing, users only via `count(distinct user_id)` on `fct_sessions`). Cohorts can be split by the first order's device and channel. Documented the funnel purchase gap. No definition changes existing numbers. Synthetic date range is now 2026-05-01 to 2026-10-27. |
| 1.0.0 | 2026-11-28 | First version: all metrics from project-brief.md section 6. |
