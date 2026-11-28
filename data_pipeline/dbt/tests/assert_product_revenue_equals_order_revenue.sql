-- Product revenue (item revenue, mart_product_performance) must equal total order revenue (fct_orders).
-- They are two views of the SAME money: this compares them, it never adds them together.
-- Returns one row when they differ. Zero rows = pass.
select product.product_revenue, orders.order_revenue
from (select sum(item_revenue) as product_revenue from {{ ref('mart_product_performance') }}) as product
cross join (select sum(purchase_revenue) as order_revenue from {{ ref('fct_orders') }}) as orders
where product.product_revenue is distinct from orders.order_revenue
