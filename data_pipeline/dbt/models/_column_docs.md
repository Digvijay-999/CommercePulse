Shared column descriptions. Each block is written once here and reused in the model .yml files with
"{{ doc('name') }}". Column meanings follow docs/data-dictionary.md (the raw data contract).

{% docs event_id %}
Unique ID of the event (synthetic: `evt_` + 9 digits). Only unique after deduplication: `stg_events` and `int_events_flagged` still hold the planted duplicate copies.
{% enddocs %}

{% docs source %}
Which source produced the row: `synthetic` or `ga4`. Always the active `COMMERCEPULSE_SOURCE`, because sources never mix.
{% enddocs %}

{% docs event_timestamp %}
When the event happened, as a UTC timestamp (microsecond precision).
{% enddocs %}

{% docs event_date %}
UTC calendar date of `event_timestamp`.
{% enddocs %}

{% docs event_name %}
What happened: `session_start`, `page_view`, `view_item`, `add_to_cart`, `begin_checkout` or `purchase`. Before filtering it can also hold names outside the contract (the planted `add_to_wishlist`).
{% enddocs %}

{% docs user_id %}
Pseudonymous user ID (synthetic: `usr_` + 6 digits; GA4: `user_pseudo_id`).
{% enddocs %}

{% docs session_id %}
Session ID (synthetic: `ses_` + 7 digits). A session is the unique `(user_id, session_id)` pair, not the session_id alone.
{% enddocs %}

{% docs device_category %}
Device type: `desktop`, `mobile` or `tablet`.
{% enddocs %}

{% docs country %}
Country name. Can be null.
{% enddocs %}

{% docs traffic_source %}
Where the visit came from, e.g. `google`, `(direct)`, `newsletter`. Can be null.
{% enddocs %}

{% docs traffic_medium %}
How the visit came, e.g. `organic`, `cpc`, `email`, `referral`, `(none)`. Can be null.
{% enddocs %}

{% docs traffic_campaign %}
Campaign name, e.g. `brand_search`. Null when the visit had no campaign.
{% enddocs %}

{% docs transaction_id %}
Order ID from the source (synthetic: `txn_` + 6 digits). Set on purchase events, null on all others. Null on a purchase means the source lost it: those purchases get a fallback order_id in `fct_orders`.
{% enddocs %}

{% docs purchase_revenue %}
Order revenue (decimal 12,2) = the sum of the purchase's `item_revenue`. Set on purchase events only, null otherwise. Order-level money: never add it to item-level `item_revenue`.
{% enddocs %}

{% docs currency %}
ISO currency code of the revenue (synthetic: always `USD`). Set on purchase events only.
{% enddocs %}

{% docs item_index %}
Position of the item inside its event: 0, 1, 2…
{% enddocs %}

{% docs item_id %}
Product ID (synthetic: `prd_` + 4 digits).
{% enddocs %}

{% docs item_name %}
Product name, e.g. `Classic Hoodie`.
{% enddocs %}

{% docs item_category %}
Product category, e.g. `Apparel`, `Electronics`.
{% enddocs %}

{% docs price %}
Unit price (decimal 12,2). Should be ≥ 0. The 15 planted negative prices sit on `view_item` items only, never on purchases.
{% enddocs %}

{% docs quantity %}
Number of units, always > 0 (synthetic: 1–3; always 1 on `view_item`).
{% enddocs %}

{% docs item_revenue %}
`price × quantity` (decimal 12,2). Item-level money: never add it to order-level `purchase_revenue`.
{% enddocs %}
