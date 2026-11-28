-- One row per kept event: one copy per event_id, a usable (user_id, session_id) pair and a known
-- event_name. Every fact table is built from this clean set. The rows left out (and why) stay
-- visible in int_events_flagged.
select * exclude (copy_number, row_status)
from {{ ref('int_events_flagged') }}
where row_status = 'kept'
