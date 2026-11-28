-- One row per order_date x device_category x channel x item_id (product).
-- Product revenue comes from item revenue only (fct_order_items). Order revenue is never added to it.
-- units_sold and item_revenue are additive over any filter (dates, devices, channels, products,
-- categories). Each item row belongs to exactly one order, and fct_orders has one row per order,
-- so the join can't multiply items.
select
    o.order_date,
    o.device_category,
    o.channel,
    i.item_id,
    -- shortcut: one name/category per product per row (constant in the synthetic data); if a source
    -- renames products or moves them between categories, add them to the grain instead.
    max(i.item_name)      as item_name,
    max(i.item_category)  as item_category,
    sum(i.quantity)       as units_sold,
    sum(i.item_revenue)   as item_revenue
from {{ ref('fct_order_items') }} as i
inner join {{ ref('fct_orders') }} as o using (order_id)
group by o.order_date, o.device_category, o.channel, i.item_id
