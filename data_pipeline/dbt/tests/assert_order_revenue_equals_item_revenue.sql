-- Per order, the order-level revenue must equal the sum of its items' revenue.
-- Returns every order where they differ (including an order with no items at all). Zero rows = pass.
-- The join repeats each order once per item, so we group back to one row per order before comparing.
select
    orders.order_id,
    orders.purchase_revenue,
    coalesce(sum(items.item_revenue), 0) as items_revenue
from {{ ref('fct_orders') }} as orders
left join {{ ref('fct_order_items') }} as items using (order_id)
group by orders.order_id, orders.purchase_revenue
having orders.purchase_revenue is distinct from coalesce(sum(items.item_revenue), 0)
