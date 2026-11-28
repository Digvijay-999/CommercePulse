-- One row per RAW event row (same row count as stg_events), each with a row_status:
-- 'kept', or the reason it is left out of everything downstream. Nothing disappears silently:
-- every raw row is here, and int_session_events keeps only the 'kept' ones.
-- Reason names match the categories in manifest.json -> invalid_rows, so they reconcile 1:1.
with numbered as (
    select
        *,
        -- 1 for the first copy of each event_id, 2, 3... for repeats.
        -- Copies are exact (tests/assert_duplicate_events_are_exact_copies.sql), so which copy
        -- counts as "first" changes nothing.
        row_number() over (partition by event_id order by event_timestamp) as copy_number
    from {{ ref('stg_events') }}
)

select
    *,
    -- The first matching reason wins, so every row gets exactly one status.
    case
        when copy_number > 1 then 'duplicate_event_id'
        when user_id is null then 'missing_user_id'
        when session_id is null then 'missing_session_id'
        when event_name is null
            or event_name not in ('session_start', 'page_view', 'view_item', 'add_to_cart', 'begin_checkout', 'purchase')
            then 'unknown_event_name'
        else 'kept'
    end as row_status
from numbered
