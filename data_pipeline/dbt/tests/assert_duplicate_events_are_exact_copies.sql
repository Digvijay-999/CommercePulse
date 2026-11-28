-- Deduplication keeps "one copy" of each event_id. That is only safe if all copies are identical:
-- otherwise which copy we keep could change between builds and change the numbers.
-- Returns every event_id whose copies differ in any column. Zero rows = pass.
select event_id, count(*) as different_versions
from (select distinct * from {{ ref('stg_events') }}) as distinct_rows
group by event_id
having count(*) > 1
