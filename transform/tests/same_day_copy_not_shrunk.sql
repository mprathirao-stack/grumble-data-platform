-- The same-day copy, which the headline numbers come from on days the lake gets no copy
-- (stg_complaints), must not have far fewer complaints than the lake's newest copy. Same rule as
-- the bronze step (#48): more than 1% fewer looks like a cut-off file, so the build fails and the
-- site keeps the last good data. Only checked when the current state comes from a copy newer than
-- the lake's.
with current_copy as (
    select max(snapshot_date) as day, count(*) as complaints
    from {{ ref('stg_complaints') }}
),

newest as (
    select snapshot_date as day, complaints
    from {{ ref('stg_copies') }}
    qualify snapshot_date = max(snapshot_date) over ()
)

select current_copy.day, current_copy.complaints, newest.day as newest_day,
       newest.complaints as newest_complaints
from current_copy, newest
where current_copy.day > newest.day
  and current_copy.complaints < newest.complaints * 0.99
