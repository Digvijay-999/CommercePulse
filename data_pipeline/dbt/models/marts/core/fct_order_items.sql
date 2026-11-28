-- One row per item in an order: (order_id, item_index).
-- Items come only from the single purchase event fct_orders kept for each order, and
-- (event_id, item_index) is unique in stg_event_items, so this join can't multiply rows.
select
    orders.order_id,
    items.item_index,
    items.item_id,
    items.item_name,
    items.item_category,
    items.price,
    items.quantity,
    items.item_revenue
from {{ ref('fct_orders') }} as orders
inner join {{ ref('stg_event_items') }} as items
    on items.event_id = orders.purchase_event_id
