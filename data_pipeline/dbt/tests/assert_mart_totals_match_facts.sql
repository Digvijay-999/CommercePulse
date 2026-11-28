-- Summed over every row, the marts must give the same totals as the facts (no lost or doubled rows).
-- mart_funnel's reached_purchase may be LOWER than converted sessions (sessions with steps out of
-- order still have real orders), but never higher.
-- Returns one row per mismatch. Zero rows = pass.
with facts as (
    select
        (select count(*) from {{ ref('fct_sessions') }})                               as sessions,
        (select count(*) filter (where has_purchase) from {{ ref('fct_sessions') }})   as converted_sessions,
        (select count(*) from {{ ref('fct_orders') }})                                 as orders,
        (select sum(purchase_revenue) from {{ ref('fct_orders') }})                    as revenue
),

marts as (
    select 'mart_daily_performance' as mart, sum(sessions) as sessions, sum(converted_sessions) as converted_sessions,
           sum(orders) as orders, sum(revenue) as revenue
    from {{ ref('mart_daily_performance') }}
    union all
    select 'mart_channel_performance', sum(sessions), sum(converted_sessions), sum(orders), sum(revenue)
    from {{ ref('mart_channel_performance') }}
)

select marts.mart, 'totals differ from facts' as problem
from marts cross join facts
where marts.sessions <> facts.sessions
   or marts.converted_sessions <> facts.converted_sessions
   or marts.orders <> facts.orders
   or marts.revenue <> facts.revenue

union all
select 'mart_funnel', 'sessions differ from fct_sessions, or reached_purchase above converted sessions'
from (select sum(sessions) as sessions, sum(reached_purchase) as reached_purchase from {{ ref('mart_funnel') }}) as funnel
cross join facts
where funnel.sessions <> facts.sessions
   or funnel.reached_purchase > facts.converted_sessions
