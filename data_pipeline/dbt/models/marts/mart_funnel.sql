-- One row per session_date x device_category x channel: how many sessions reached each funnel step
-- in strict timestamp order (the rule lives in int_session_funnel).
-- All columns are additive session counts. Step rates are computed after summing, e.g.
-- sum(reached_cart) / sum(sessions), or step to step: sum(reached_cart) / sum(reached_view).
-- reached_purchase can be lower than converted sessions: a session whose purchase is not preceded by
-- a strictly ordered view -> cart -> checkout still has a real order, but doesn't complete the funnel.
select
    s.session_date,
    s.device_category,
    s.channel,
    count(*)                                   as sessions,
    count(*) filter (where f.reached_view)     as reached_view,
    count(*) filter (where f.reached_cart)     as reached_cart,
    count(*) filter (where f.reached_checkout) as reached_checkout,
    count(*) filter (where f.reached_purchase) as reached_purchase
from {{ ref('fct_sessions') }} as s
inner join {{ ref('int_session_funnel') }} as f using (user_id, session_id)
group by s.session_date, s.device_category, s.channel
