{{ config(severity='warn') }}
-- The newest copy of the bulk file has far fewer complaints than the copy before it.
-- The bronze step already refuses such a copy (grumble.ingest.bronze.MAX_DROP_SHARE, 1%), so this
-- only fires for a drop someone let through on purpose with `grumble bronze --max-drop`, and it
-- keeps that drop visible on the status page. See docs/operations.md.
with copies as (
    select snapshot_date, count(*) as complaints
    from {{ ref('stg_complaint_versions') }}
    group by snapshot_date
),

newest_two as (
    select
        snapshot_date,
        complaints,
        lag(complaints) over (order by snapshot_date) as previous_complaints
    from copies
    qualify snapshot_date = max(snapshot_date) over ()
)

select *
from newest_two
where complaints < previous_complaints * (1 - 0.01)
