-- Staging for experiment_events. Grain: one row per event (all purchases). Only casts and light cleanup.
select
    cast(event_id as varchar)            as event_id,
    cast(experiment_id as varchar)       as experiment_id,
    cast(user_id as varchar)             as user_id,
    cast(event_timestamp as timestamptz) as event_timestamp,
    lower(trim(event_name))              as event_name
from {{ source('experiment', 'experiment_events') }}
