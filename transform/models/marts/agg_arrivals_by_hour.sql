-- Gold: when complaints arrive, by weekday and hour (US Eastern), from the API's timestamps.
-- Averages per day of that weekday, so a weekday that occurs five times in the window is not
-- counted as more.
with arrivals as (
    select
        received_at_eastern,
        cast(received_at_eastern as date)                       as day_eastern
    from {{ ref('stg_api_complaints') }}
),

-- whole Eastern days only: the window's first and last days are partly outside it
whole_days as (
    select day_eastern, isodow(day_eastern) as weekday
    from arrivals
    group by 1
    having day_eastern > (select min(day_eastern) from arrivals)
       and day_eastern < (select max(day_eastern) from arrivals)
),

weekdays as (
    select weekday, count(*) as weekdays_in_window from whole_days group by 1
)

select
    d.weekday,
    hour(a.received_at_eastern)                                 as hour_eastern,
    count(*)                                                    as complaints,
    -- every such weekday in the window, including ones with no complaint in this hour
    any_value(w.weekdays_in_window)                             as weekdays_in_window,
    round(count(*) / any_value(w.weekdays_in_window), 1)        as per_day
from arrivals a
join whole_days d using (day_eastern)
join weekdays w on w.weekday = d.weekday
group by 1, 2
