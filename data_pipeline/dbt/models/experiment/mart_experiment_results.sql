-- Grain: one row per experiment. Both arms side by side, the lift, and a 95% confidence interval for the
-- difference in conversion rates (treatment - control). Method (docs/metric-definitions.md, "Experiment"):
-- two-proportion normal approximation, unpooled standard error (Wald interval):
--     p        = conversions / users                                 (per arm)
--     diff     = p_treatment - p_control                             (absolute lift)
--     se       = sqrt( p_c * (1 - p_c) / n_c  +  p_t * (1 - p_t) / n_t )
--     interval = diff -/+ 1.959964 * se                             (1.959964 = 97.5th percentile of N(0, 1))
-- Rates are stored unrounded; the API rounds them.
with arms as (
    select
        experiment_id,
        count(*) filter (where variant = 'control')                    as control_users,
        count(*) filter (where variant = 'control' and converted)      as control_conversions,
        count(*) filter (where variant = 'treatment')                  as treatment_users,
        count(*) filter (where variant = 'treatment' and converted)    as treatment_conversions
    from {{ ref('int_experiment_users') }}
    group by experiment_id
),

rates as (
    select
        *,
        control_conversions / nullif(control_users, 0)::double         as control_conversion_rate,
        treatment_conversions / nullif(treatment_users, 0)::double     as treatment_conversion_rate
    from arms
),

difference as (
    select
        *,
        treatment_conversion_rate - control_conversion_rate as absolute_lift,
        sqrt(
            control_conversion_rate * (1 - control_conversion_rate) / control_users
            + treatment_conversion_rate * (1 - treatment_conversion_rate) / treatment_users
        ) as standard_error
    from rates
)

select
    experiment_id,
    control_users,
    control_conversions,
    control_conversion_rate,
    treatment_users,
    treatment_conversions,
    treatment_conversion_rate,
    absolute_lift,
    absolute_lift / nullif(control_conversion_rate, 0)         as relative_lift,
    standard_error,
    0.95::double                                                as confidence_level,
    absolute_lift - 1.959964 * standard_error                   as ci_lower,
    absolute_lift + 1.959964 * standard_error                   as ci_upper,
    -- Sample-ratio check: with a fair 50/50 coin, control_users ~ Binomial(n, 0.5), so
    -- z = (control_users - n/2) / sqrt(n/4). |z| > 3.29 happens by chance less than 1 time in 1000 (p < 0.001):
    -- then the assignment is probably broken and the results can't be trusted.
    control_users / (control_users + treatment_users)::double  as control_share,
    (control_users - (control_users + treatment_users) / 2.0)
        / sqrt((control_users + treatment_users) / 4.0)         as sample_ratio_z,
    abs((control_users - (control_users + treatment_users) / 2.0)
        / sqrt((control_users + treatment_users) / 4.0)) <= 3.29 as sample_ratio_ok
from difference
