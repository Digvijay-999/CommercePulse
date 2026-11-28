-- One row per session = one (user_id, session_id) pair, built from kept events only.
-- The reached_* / has_purchase flags only say "this event happened in the session".
-- The strictly ordered funnel (view -> cart -> checkout -> purchase by timestamp) is int_session_funnel.
with sessions as (
select
    user_id,
    session_id,
    min(event_timestamp) as session_start_at,
    max(event_timestamp) as session_end_at,
    min(event_date)      as session_date,

    -- Session details come from the session's first event (ties broken by event_id, so the result
    -- is always the same). In the synthetic data every event of a session carries the same values.
    first(device_category  order by event_timestamp, event_id) as device_category,
    first(country          order by event_timestamp, event_id) as country,
    first(traffic_source   order by event_timestamp, event_id) as traffic_source,
    first(traffic_medium   order by event_timestamp, event_id) as traffic_medium,
    first(traffic_campaign order by event_timestamp, event_id) as traffic_campaign,

    count(*)                                               as event_count,
    count(*) filter (where event_name = 'page_view')       as page_view_count,
    count(*) filter (where event_name = 'view_item')       as view_item_count,
    count(*) filter (where event_name = 'add_to_cart')     as add_to_cart_count,
    count(*) filter (where event_name = 'begin_checkout')  as begin_checkout_count,
    count(*) filter (where event_name = 'purchase')        as purchase_count,

    bool_or(event_name = 'view_item')      as reached_view,
    bool_or(event_name = 'add_to_cart')    as reached_cart,
    bool_or(event_name = 'begin_checkout') as reached_checkout,
    bool_or(event_name = 'purchase')       as has_purchase
from {{ ref('int_session_events') }}
group by user_id, session_id
)

-- channel: the simplified mapping (seeds/channel_mapping_simplified.csv). A seed row with an empty
-- source matches any source with that medium. No match -> 'Other'.
select
    sessions.*,
    coalesce(mapping.channel, 'Other') as channel
from sessions
left join {{ ref('channel_mapping_simplified') }} as mapping
    on mapping.traffic_medium = sessions.traffic_medium
    and (mapping.traffic_source = sessions.traffic_source or mapping.traffic_source is null)
-- If an exact-source row and an any-source row both match, the exact one wins (one row per session).
qualify row_number() over (
    partition by sessions.user_id, sessions.session_id
    order by mapping.traffic_source nulls last
) = 1
