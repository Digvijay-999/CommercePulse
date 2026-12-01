-- Every experiment purchase happens after its user's assignment. int_experiment_users only counts purchases
-- after the assignment, so this proves no purchase is silently left out of the conversions.
-- Returns the bad events. Zero rows = pass.
select e.*
from {{ ref('stg_experiment_events') }} as e
inner join {{ ref('stg_experiment_assignments') }} as a using (experiment_id, user_id)
where e.event_timestamp <= a.assigned_at
