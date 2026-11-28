-- One row per order, built from kept purchase events (planted duplicate copies are already gone,
-- so a duplicated purchase event can't create a second order).
-- order_id = transaction_id. A purchase without a transaction_id still is a real order with real
-- revenue, so it gets a fallback id: 'fallback_' + its own event_id (unique, and never looks like
-- a real 'txn_...' id). is_fallback_order_id marks those orders.
with purchases as (
    select
        coalesce(transaction_id, 'fallback_' || event_id) as order_id,
        transaction_id is null                            as is_fallback_order_id,
        transaction_id,
        event_id                                          as purchase_event_id,
        user_id,
        session_id,
        event_timestamp                                   as ordered_at,
        event_date                                        as order_date,
        purchase_revenue,
        currency
    from {{ ref('int_session_events') }}
    where event_name = 'purchase'
)

select
    *,
    -- How many purchase events carried this order_id. Always 1 in the synthetic data.
    count(*) over (partition by order_id) as purchase_event_count
from purchases
-- If several purchase events ever share one transaction_id, keep only the first one:
-- an order is counted once and its revenue taken once.
qualify row_number() over (partition by order_id order by ordered_at, purchase_event_id) = 1
