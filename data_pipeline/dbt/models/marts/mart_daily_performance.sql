-- One row per report_date x device_category x channel.
-- mart_channel_performance summed over traffic source and medium. All columns are additive: the API
-- sums them over any filter, then computes session conversion rate = sum(converted_sessions) /
-- sum(sessions) and AOV = sum(revenue) / sum(orders). Users are NOT here: distinct users can't be
-- added up across rows, so the API counts them with count(distinct user_id) on fct_sessions.
select
    report_date,
    device_category,
    channel,
    sum(sessions)            as sessions,
    sum(converted_sessions)  as converted_sessions,
    sum(orders)              as orders,
    sum(revenue)             as revenue
from {{ ref('mart_channel_performance') }}
group by report_date, device_category, channel
