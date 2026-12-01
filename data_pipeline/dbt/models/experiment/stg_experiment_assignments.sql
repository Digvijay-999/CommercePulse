-- Staging for experiment_assignments. Grain: one row per experiment x user. Only casts and light cleanup.
select
    cast(experiment_id as varchar)      as experiment_id,
    cast(user_id as varchar)            as user_id,
    lower(trim(variant))                as variant,
    cast(assigned_at as timestamptz)    as assigned_at
from {{ source('experiment', 'experiment_assignments') }}
