-- Silver: one row per copy of the bulk file in the lake: how it is stored, how many complaints it
-- added, changed and removed, and how many it holds (#32).
{%- set copies = bronze_copies() %}
with copies as (
    {%- if copies %}
    select * from (values
        {%- for c in copies %}
        (date '{{ c.day }}', {{ 'true' if c.changes else 'false' }}){{ ',' if not loop.last }}
        {%- endfor %}
    ) as t(snapshot_date, stored_as_changes)
    {%- else %}
    select null::date as snapshot_date, null::boolean as stored_as_changes where false
    {%- endif %}
),

counts as (
    select
        snapshot_date,
        count(*) filter (where change = 'added')   as added,
        count(*) filter (where change = 'changed') as changed,
        count(*) filter (where change = 'removed') as removed
    from {{ ref('stg_complaint_changes') }}
    group by 1
)

select
    snapshot_date,
    lag(snapshot_date) over (order by snapshot_date)                        as previous_snapshot,
    stored_as_changes,
    coalesce(added, 0)                                                      as added,
    coalesce(changed, 0)                                                    as changed,
    coalesce(removed, 0)                                                    as removed,
    cast(sum(coalesce(added, 0) - coalesce(removed, 0))
         over (order by snapshot_date) as bigint)                           as complaints
from copies
left join counts using (snapshot_date)
