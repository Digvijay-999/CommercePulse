-- One row per session (user_id, session_id) with the time each funnel step was reached IN STRICT ORDER:
-- view_item -> add_to_cart -> begin_checkout -> purchase.
-- The rule: a step counts only if it happens strictly AFTER the time the previous step was reached,
-- in the same session. Equal timestamps do not count. Each step uses the FIRST matching event after
-- the previous step, so repeats don't matter. Once a step is missing, every later step is missing too.
-- Example: view 10:00, checkout 10:01, cart 10:02 -> reaches view and cart, NOT checkout or purchase.
with sessions as (
    select distinct user_id, session_id
    from {{ ref('int_session_events') }}
),

viewed as (
    select user_id, session_id, min(event_timestamp) as view_at
    from {{ ref('int_session_events') }}
    where event_name = 'view_item'
    group by user_id, session_id
),

carted as (
    select e.user_id, e.session_id, min(e.event_timestamp) as cart_at
    from {{ ref('int_session_events') }} as e
    inner join viewed as prev using (user_id, session_id)
    where e.event_name = 'add_to_cart' and e.event_timestamp > prev.view_at
    group by e.user_id, e.session_id
),

checked_out as (
    select e.user_id, e.session_id, min(e.event_timestamp) as checkout_at
    from {{ ref('int_session_events') }} as e
    inner join carted as prev using (user_id, session_id)
    where e.event_name = 'begin_checkout' and e.event_timestamp > prev.cart_at
    group by e.user_id, e.session_id
),

purchased as (
    select e.user_id, e.session_id, min(e.event_timestamp) as purchase_at
    from {{ ref('int_session_events') }} as e
    inner join checked_out as prev using (user_id, session_id)
    where e.event_name = 'purchase' and e.event_timestamp > prev.checkout_at
    group by e.user_id, e.session_id
)

select
    user_id,
    session_id,
    view_at,
    cart_at,
    checkout_at,
    purchase_at,
    view_at is not null     as reached_view,
    cart_at is not null     as reached_cart,
    checkout_at is not null as reached_checkout,
    purchase_at is not null as reached_purchase
from sessions
left join viewed      using (user_id, session_id)
left join carted      using (user_id, session_id)
left join checked_out using (user_id, session_id)
left join purchased   using (user_id, session_id)
