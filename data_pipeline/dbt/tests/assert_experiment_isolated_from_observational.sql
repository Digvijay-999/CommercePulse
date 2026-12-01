-- The experiment and the observational data never mix: no user id appears on both sides.
-- int_events_flagged holds every raw observational row (also the excluded ones), and every observational fact and
-- mart is built from it, so checking it plus the two user-level facts covers them all.
-- (Row counts: assert_mart_totals_match_facts and reconcile.py prove the observational marts add up to exactly the
-- observational raw rows, so no experiment row can be in them either.)
-- Returns one row per shared user id. Zero rows = pass.
with experiment_users as (
    select user_id from {{ ref('stg_experiment_assignments') }}
    union
    select user_id from {{ ref('stg_experiment_events') }}
),

observational_users as (
    select user_id from {{ ref('int_events_flagged') }} where user_id is not null
    union
    select user_id from {{ ref('fct_sessions') }}
    union
    select user_id from {{ ref('fct_orders') }}
)

select 'shared user id' as problem, user_id
from experiment_users
intersect
select 'shared user id', user_id
from observational_users
