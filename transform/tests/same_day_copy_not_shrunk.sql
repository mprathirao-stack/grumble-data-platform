-- The same-day copy, which the headline numbers come from on most days (stg_complaints), must not
-- have far fewer complaints than the lake's newest weekly copy. Same rule as the bronze step (#48):
-- more than 1% fewer looks like a cut-off file, so the build fails and the site keeps the last good
-- data. Only checked when the current state comes from a copy newer than the lake's.
with current_copy as (
    select max(snapshot_date) as day, count(*) as complaints
    from {{ ref('stg_complaints') }}
),

weekly as (
    select snapshot_date as day, count(*) as complaints
    from {{ ref('stg_complaint_versions') }}
    where snapshot_date = (select max(snapshot_date) from {{ ref('stg_complaint_versions') }})
    group by snapshot_date
)

select current_copy.day, current_copy.complaints, weekly.day as weekly_day,
       weekly.complaints as weekly_complaints
from current_copy, weekly
where current_copy.day > weekly.day
  and current_copy.complaints < weekly.complaints * 0.99
