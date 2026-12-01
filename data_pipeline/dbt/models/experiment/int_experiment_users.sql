-- Grain: one row per experiment x assigned user. "Converted" = at least one purchase AFTER the assignment
-- (a user who buys twice is still one conversion). The unit of analysis is the user, because the coin flip
-- happened per user.
select
    a.experiment_id,
    a.user_id,
    a.variant,
    a.assigned_at,
    count(e.event_id)      as purchases,
    count(e.event_id) > 0  as converted
from {{ ref('stg_experiment_assignments') }} as a
left join {{ ref('stg_experiment_events') }} as e
    on  e.experiment_id = a.experiment_id
    and e.user_id = a.user_id
    and e.event_name = 'purchase'
    and e.event_timestamp > a.assigned_at
group by a.experiment_id, a.user_id, a.variant, a.assigned_at
