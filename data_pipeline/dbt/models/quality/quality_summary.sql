-- One row per quality check. Two kinds:
--   structural: a bug in OUR pipeline (duplicate keys, orphan rows, counts that don't match the
--               manifest). Severity error. Expected count 0.
--   tolerated:  a known quirk of the SOURCE data (planted invalid rows, out-of-order sessions).
--               Severity warn. They are counted, never hidden, and never crash the build.
-- expected_count: what the row count should be. Structural: 0. Tolerated: the number the manifest says
-- was planted, or null when nobody knows in advance (e.g. a real GA4 source).
-- status: 'fail' when an expected count is known and differs (a structural bug, OR a planted quirk we
--         no longer detect correctly), 'warn' when a tolerated quirk has rows, else 'pass'.
-- A dbt test fails the build when any status is 'fail' (_quality.yml).
with manifest as (
    select cast(content as json) as m
    from {{ source('raw', 'manifest') }}
),

planted as (
    -- Synthetic manifests list every planted category; a category missing from that list means 0.
    -- Without an invalid_rows section (GA4) nothing was planted on purpose, so nothing is expected.
    select
        json_extract(m, '$.invalid_rows') is not null                    as is_planted_source,
        cast(json_extract(m, '$.row_counts."raw_events.parquet"') as bigint)       as raw_events_rows,
        cast(json_extract(m, '$.row_counts."raw_event_items.parquet"') as bigint)  as raw_event_items_rows,
        cast(json_extract(m, '$.invalid_rows.duplicate_event_id.rows') as bigint)               as duplicate_event_id,
        cast(json_extract(m, '$.invalid_rows.missing_user_id.rows') as bigint)                  as missing_user_id,
        cast(json_extract(m, '$.invalid_rows.missing_session_id.rows') as bigint)               as missing_session_id,
        cast(json_extract(m, '$.invalid_rows.unknown_event_name.rows') as bigint)               as unknown_event_name,
        cast(json_extract(m, '$.invalid_rows.purchase_missing_transaction_id.rows') as bigint)  as purchase_missing_transaction_id,
        cast(json_extract(m, '$.invalid_rows.negative_price.rows') as bigint)                   as negative_price,
        cast(json_extract(m, '$.out_of_order_sessions.sessions') as bigint)                     as out_of_order_sessions,
        cast(json_extract(m, '$.out_of_order_sessions.with_purchase') as bigint)                as out_of_order_with_purchase
    from manifest
),

expected as (
    -- planted counts: missing from a planted source's manifest = 0; no planted source = unknown (null)
    select
        raw_events_rows,
        raw_event_items_rows,
        case when is_planted_source then coalesce(duplicate_event_id, 0) end              as duplicate_event_id,
        case when is_planted_source then coalesce(missing_user_id, 0) end                 as missing_user_id,
        case when is_planted_source then coalesce(missing_session_id, 0) end              as missing_session_id,
        case when is_planted_source then coalesce(unknown_event_name, 0) end              as unknown_event_name,
        case when is_planted_source then coalesce(purchase_missing_transaction_id, 0) end as purchase_missing_transaction_id,
        case when is_planted_source then coalesce(negative_price, 0) end                  as negative_price,
        -- the generator only removes session ids from page_view events, never from purchases
        case when is_planted_source then 0 end                                            as purchases_dropped,
        -- the generator gives every purchase its own transaction_id
        case when is_planted_source then 0 end                                            as purchases_sharing_transaction_id,
        case when is_planted_source then coalesce(out_of_order_sessions, 0) end           as out_of_order_sessions,
        case when is_planted_source then coalesce(out_of_order_with_purchase, 0) end      as funnel_purchase_gap
    from planted
),

flagged as (
    select row_status, event_name, transaction_id, purchase_revenue, copy_number
    from {{ ref('int_events_flagged') }}
),

-- Sessions with unordered (fct_sessions) and strictly ordered (int_session_funnel) step flags side by side.
session_steps as (
    select
        s.user_id,
        s.session_id,
        s.reached_cart     as has_cart_event,
        s.reached_checkout as has_checkout_event,
        s.has_purchase     as has_purchase_event,
        f.reached_view,
        f.reached_cart,
        f.reached_checkout,
        f.reached_purchase
    from {{ ref('fct_sessions') }} as s
    inner join {{ ref('int_session_funnel') }} as f using (user_id, session_id)
),

session_revenue as (
    select user_id, session_id, sum(purchase_revenue) as revenue
    from {{ ref('fct_orders') }}
    group by user_id, session_id
),

checks as (
    -- ---------- structural: our own pipeline ----------
    select
        'raw_events_rows_match_manifest' as check_name, 'structural' as check_type,
        abs((select count(*) from {{ ref('stg_events') }}) - (select raw_events_rows from expected)) as rows_affected,
        null::decimal(18, 2) as revenue_affected,
        0 as expected_count,
        'Difference between the raw_events row count and manifest.json row_counts.' as description

    union all
    select
        'raw_event_items_rows_match_manifest', 'structural',
        abs((select count(*) from {{ ref('stg_event_items') }}) - (select raw_event_items_rows from expected)),
        null, 0,
        'Difference between the raw_event_items row count and manifest.json row_counts.'

    union all
    select
        'duplicate_order_id', 'structural',
        (select count(*) - count(distinct order_id) from {{ ref('fct_orders') }}),
        null, 0,
        'Extra rows in fct_orders for an order_id that is already there.'

    union all
    select
        'duplicate_session_key', 'structural',
        (select count(*) - count(distinct (user_id, session_id)) from {{ ref('fct_sessions') }}),
        null, 0,
        'Extra rows in fct_sessions for a (user_id, session_id) pair that is already there.'

    union all
    select
        'orphan_order_items', 'structural',
        (select count(*) from {{ ref('fct_order_items') }} where order_id not in (select order_id from {{ ref('fct_orders') }})),
        null, 0,
        'Rows in fct_order_items whose order is not in fct_orders.'

    union all
    select
        'order_revenue_not_equal_item_revenue', 'structural',
        count(*), sum(abs(purchase_revenue - items_revenue)), 0,
        'Orders whose purchase_revenue differs from the sum of their item_revenue.'
    from (
        select o.order_id, o.purchase_revenue, coalesce(sum(i.item_revenue), 0) as items_revenue
        from {{ ref('fct_orders') }} as o
        left join {{ ref('fct_order_items') }} as i using (order_id)
        group by o.order_id, o.purchase_revenue
    ) as per_order
    where purchase_revenue is distinct from items_revenue

    -- ---------- tolerated: quirks of the source data ----------
    union all
    select
        'duplicate_event_id', 'tolerated',
        count(*), sum(purchase_revenue), (select duplicate_event_id from expected),
        'Extra copies of an event_id. Removed (one copy kept); revenue_affected would have been double counted.'
    from flagged where row_status = 'duplicate_event_id'

    union all
    select
        'missing_user_id', 'tolerated',
        count(*), sum(purchase_revenue), (select missing_user_id from expected),
        'Events without a user_id. Excluded: they cannot belong to a session.'
    from flagged where row_status = 'missing_user_id'

    union all
    select
        'missing_session_id', 'tolerated',
        count(*), sum(purchase_revenue), (select missing_session_id from expected),
        'Events without a session_id. Excluded: they cannot belong to a session.'
    from flagged where row_status = 'missing_session_id'

    union all
    select
        'unknown_event_name', 'tolerated',
        count(*), null, (select unknown_event_name from expected),
        'Events whose event_name is not in the contract. Excluded.'
    from flagged where row_status = 'unknown_event_name'

    union all
    select
        'purchase_missing_transaction_id', 'tolerated',
        count(*), sum(purchase_revenue), (select purchase_missing_transaction_id from expected),
        'Purchases without a transaction_id. Kept as orders with a fallback order_id; revenue_affected IS in Revenue.'
    from flagged where row_status = 'kept' and event_name = 'purchase' and transaction_id is null

    union all
    select
        'purchases_sharing_transaction_id', 'tolerated',
        count(*), sum(purchase_revenue), (select purchases_sharing_transaction_id from expected),
        'Extra purchase events whose transaction_id was already used by an earlier purchase. Only the first one becomes the order; revenue_affected (of the extra events) is NOT in Revenue.'
    from (
        select
            purchase_revenue,
            row_number() over (partition by transaction_id order by event_timestamp, event_id) as nth_purchase
        from {{ ref('int_session_events') }}
        where event_name = 'purchase' and transaction_id is not null
    ) as purchases
    where nth_purchase > 1

    union all
    select
        'negative_price', 'tolerated',
        count(*), null, (select negative_price from expected),
        'Item rows with a negative price. Kept in staging; none are on purchases, so revenue is not affected.'
    from {{ ref('stg_event_items') }} where price < 0

    union all
    select
        'purchases_dropped_missing_session_id', 'tolerated',
        count(*), sum(purchase_revenue), (select purchases_dropped from expected),
        'Purchase events excluded because their session_id (or user_id) is missing. revenue_affected is NOT in Revenue.'
    from flagged where event_name = 'purchase' and row_status in ('missing_session_id', 'missing_user_id')

    union all
    select
        'out_of_order_sessions', 'tolerated',
        count(*), null, (select out_of_order_sessions from expected),
        'Valid sessions with a funnel event that happened before the previous step was reached (e.g. checkout before add_to_cart). They stay in the data; the strict funnel stops at the last step reached in order.'
    from session_steps
    where (reached_view and has_cart_event and not reached_cart)
       or (reached_cart and has_checkout_event and not reached_checkout)
       or (reached_checkout and has_purchase_event and not reached_purchase)

    union all
    select
        'funnel_purchase_gap', 'tolerated',
        count(*), sum(r.revenue), (select funnel_purchase_gap from expected),
        'Converted sessions that do not reach the purchase step of the strict funnel, so mart_funnel.reached_purchase is lower than converted_sessions by this many. Their orders and revenue are real and counted.'
    from session_steps as s
    left join session_revenue as r using (user_id, session_id)
    where s.has_purchase_event and not s.reached_purchase

    union all
    -- Structural: lopsided arms mean the random assignment is broken, so the experiment results can't be trusted.
    select
        'experiment_sample_ratio', 'structural',
        count(*) filter (where not sample_ratio_ok), null, 0,
        'Experiments whose arms are not about 50/50 (sample-ratio mismatch: |z| > 3.29, p < 0.001; see mart_experiment_results). Separate synthetic A/B dataset, not the observational data.'
    from {{ ref('mart_experiment_results') }}
)

select
    check_name,
    check_type,
    case check_type when 'structural' then 'error' else 'warn' end as severity,
    rows_affected,
    revenue_affected,
    expected_count,
    case
        when expected_count is not null and rows_affected <> expected_count then 'fail'
        when check_type = 'tolerated' and rows_affected > 0 then 'warn'
        else 'pass'
    end as status,
    description
from checks
