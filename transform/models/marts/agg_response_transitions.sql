-- Gold: how the company's response moved between consecutive snapshots, e.g. "In progress" ->
-- "Closed with explanation". Only complaints present in both snapshots whose response changed.
with ordered as (
    select
        complaint_id,
        snapshot_date,
        company_response,
        lag(company_response) over w     as previous_response,
        lag(snapshot_date) over w        as previous_snapshot
    from {{ ref('stg_complaint_versions') }}
    window w as (partition by complaint_id order by snapshot_date)
),

pairs as (
    select
        lag(snapshot_date) over (order by snapshot_date)     as from_snapshot,
        snapshot_date                                        as to_snapshot
    from (select distinct snapshot_date from {{ ref('stg_complaint_versions') }})
)

select
    ordered.previous_snapshot      as from_snapshot,
    ordered.snapshot_date          as to_snapshot,
    ordered.previous_response      as from_response,
    ordered.company_response       as to_response,
    count(*)                       as complaints
from ordered
-- consecutive snapshots only: a complaint missing in between is counted in agg_snapshot_changes
join pairs
    on pairs.to_snapshot = ordered.snapshot_date
   and pairs.from_snapshot = ordered.previous_snapshot
where ordered.previous_response <> ordered.company_response
group by all
