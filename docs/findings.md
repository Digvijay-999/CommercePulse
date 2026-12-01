# Findings

> **Synthetic data.** Everything below comes from the generated demo data (seed `20261124` for the shop events,
> seed `20261201` for the experiment), not from a real business. The patterns exist because the generator put them
> there ([data-sources.md](data-sources.md)). What these findings show is that the pipeline **gets the planted
> truth back** through every layer, and how you would read the same views on real data.

Each query was run on `data/warehouse/synthetic.duckdb` after `uv run poe pipeline` on 2026-12-01, with DuckDB 1.5.5
(read-only). The outputs are pasted as printed, minus DuckDB's column-type row.

Overall, for context:

```sql
select sum(sessions) as sessions, sum(orders) as orders, round(sum(revenue), 2) as revenue,
       round(sum(revenue) / sum(orders), 2) as aov,
       round(sum(converted_sessions) / sum(sessions), 4) as session_conversion_rate
from mart_daily_performance
```
```
┌──────────┬────────┬───────────────┬────────┬─────────────────────────┐
│ sessions │ orders │    revenue    │  aov   │ session_conversion_rate │
├──────────┼────────┼───────────────┼────────┼─────────────────────────┤
│   120000 │   4598 │     434707.46 │  94.54 │                  0.0383 │
└──────────┴────────┴───────────────┴────────┴─────────────────────────┘
```

AOV and conversion are ratios: they are computed from the summed counts (`sum(revenue) / sum(orders)`), never by
averaging daily ratios ([metric-definitions.md](metric-definitions.md)).

## 1. The biggest leak in the funnel is product view → add to cart

```sql
select sum(sessions) as sessions, sum(reached_view) as viewed, sum(reached_cart) as carted,
       sum(reached_checkout) as checked_out, sum(reached_purchase) as purchased,
       round(sum(reached_cart) / sum(reached_view), 4) as view_to_cart,
       round(sum(reached_checkout) / sum(reached_cart), 4) as cart_to_checkout,
       round(sum(reached_purchase) / sum(reached_checkout), 4) as checkout_to_purchase
from mart_funnel
```
```
┌──────────┬────────┬────────┬─────────────┬───────────┬──────────────┬──────────────────┬──────────────────────┐
│ sessions │ viewed │ carted │ checked_out │ purchased │ view_to_cart │ cart_to_checkout │ checkout_to_purchase │
├──────────┼────────┼────────┼─────────────┼───────────┼──────────────┼──────────────────┼──────────────────────┤
│   120000 │  74617 │  13594 │        7503 │      4585 │       0.1822 │           0.5519 │               0.6111 │
└──────────┴────────┴────────┴─────────────┴───────────┴──────────────┴──────────────────┴──────────────────────┘
```

- Only **18.2%** of sessions that view a product add one to the cart. After that, 55.2% go on to checkout and
  61.1% of those buy. On real data, product pages and add-to-cart would be the first place to look.
- **Planted vs measured:** the generator's base chances were 17% (times device and channel multipliers that average
  a bit above 1), 55% and 62%. The measured 55.2% matches the planted 55%.
- **Why `purchased` (4,585) is lower than orders (4,598):** the funnel is *strict* (steps must happen in timestamp
  order). The 13 planted out-of-order sessions that bought anyway don't reach the purchase step. That gap of exactly 13
  is expected; `quality_summary` (`funnel_purchase_gap`) and `reconcile.py` both check it.

## 2. Mobile brings the most sessions but converts worst

```sql
select device_category, sum(sessions) as sessions, sum(converted_sessions) as converted,
       round(sum(converted_sessions) / sum(sessions), 4) as conversion_rate,
       round(sum(revenue) / sum(orders), 2) as aov
from mart_daily_performance
group by device_category
order by conversion_rate desc
```
```
┌─────────────────┬──────────┬───────────┬─────────────────┬────────┐
│ device_category │ sessions │ converted │ conversion_rate │  aov   │
├─────────────────┼──────────┼───────────┼─────────────────┼────────┤
│ desktop         │    49824 │      2449 │          0.0492 │  95.36 │
│ tablet          │     9831 │       373 │          0.0379 │   87.7 │
│ mobile          │    60345 │      1776 │          0.0294 │  94.85 │
└─────────────────┴──────────┴───────────┴─────────────────┴────────┘
```

- Mobile has **50%** of sessions but converts at **2.94%**, against **4.92%** on desktop. Order value is about the
  same (94.85 vs 95.36), so the gap is in *whether* people buy, not in *how much*.
- **Planted:** the generator multiplies the add-to-cart chance by 0.80 on mobile and 1.25 on desktop.
- This is observational data, so it shows a difference, not a cause. On real data, mobile users might differ in
  intent, channel or country. The randomized experiment below is the kind of data that can show a cause.

By channel, Email converts best and Paid Social worst (the planted channel multipliers are 1.5 and 0.7):

```sql
select channel, sum(sessions) as sessions,
       round(sum(converted_sessions) / sum(sessions), 4) as conversion_rate,
       round(sum(revenue), 2) as revenue
from mart_daily_performance
group by channel
order by conversion_rate desc
```
```
┌────────────────┬──────────┬─────────────────┬───────────────┐
│    channel     │ sessions │ conversion_rate │    revenue    │
├────────────────┼──────────┼─────────────────┼───────────────┤
│ Email          │    11900 │          0.0551 │      61408.03 │
│ Direct         │    24064 │          0.0443 │     107718.69 │
│ Paid Search    │    21743 │          0.0404 │      84597.86 │
│ Organic Search │    42087 │          0.0347 │     136088.78 │
│ Referral       │     6003 │          0.0282 │      13726.44 │
│ Paid Social    │    14203 │           0.026 │      31167.66 │
└────────────────┴──────────┴─────────────────┴───────────────┘
```

## 3. The new checkout button wins: +2.4 points, 95% CI +1.6 to +3.3 points (planted effect)

```sql
select control_users, control_conversions, control_conversion_rate,
       treatment_users, treatment_conversions, treatment_conversion_rate,
       absolute_lift, relative_lift, ci_lower, ci_upper, control_share, sample_ratio_ok
from mart_experiment_results
```
```
control_users             9965
control_conversions       969
control_conversion_rate   0.09724034119417962
treatment_users           10035
treatment_conversions     1220
treatment_conversion_rate 0.12157448928749377
absolute_lift             0.024334148093314148
relative_lift             0.2502474569142162
ci_lower                  0.015689959350026983
ci_upper                  0.03297833683660131
control_share             0.49825
sample_ratio_ok           true
```
(DuckDB printed this as one wide row; it is shown one column per line here so it fits the page.)

- Control converts at **9.72%** and treatment at **12.16%**: **+2.43 percentage points** (+25.0% relative).
- 95% confidence interval for the difference: **+1.57 to +3.30 points**. It doesn't include 0, so the result is
  very unlikely to be chance alone.
- **Planted effect:** the true rates are 10% and 12% (+2.0 points). The interval contains the true +2.0, which is
  what a 95% interval should do most of the time.
- The split is healthy: 49.8% control (`sample_ratio_ok = true`). A lopsided split would fail this check, and a dbt
  unit test proves that a 60/40 split does.
- Because users were assigned at random, this *is* evidence of cause and effect. But the effect is planted, so it shows
  the method works, not that a real button does.
