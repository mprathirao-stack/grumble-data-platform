-- Calendar from the first complaint to the newest snapshot.
with bounds as (
    select min(date_received) as first_day, max(snapshot_date) as last_day
    from {{ ref('stg_complaints') }}
)

select
    cast(d as date)                       as date_day,
    year(d)                               as year,
    quarter(d)                            as quarter,
    month(d)                              as month,
    cast(date_trunc('month', d) as date)  as month_start,
    cast(date_trunc('week', d) as date)   as week_start,
    isodow(d)                             as weekday  -- ISO: 1 = Monday to 7 = Sunday
from bounds, range(bounds.first_day, bounds.last_day + interval 1 day, interval 1 day) as t(d)
