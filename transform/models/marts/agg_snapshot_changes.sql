-- Gold: what changed between each pair of consecutive snapshots.
-- Reused as it is when its input and code are unchanged (macros/reuse_history.sql, #52).
{% if history_is_current(['from_snapshot', 'to_snapshot']) %}
select * from {{ this }}
{% else %}
with pairs as (
    select
        lag(snapshot_date) over (order by snapshot_date)     as from_snapshot,
        snapshot_date                                        as to_snapshot
    from (select distinct snapshot_date from {{ ref('stg_complaint_versions') }})
    qualify from_snapshot is not null
),

-- Each pair's two sides, built separately so the outer join below keeps rows found on one side only.
before as (
    select p.from_snapshot, p.to_snapshot, v.*
    from pairs p join {{ ref('stg_complaint_versions') }} v on v.snapshot_date = p.from_snapshot
),

after as (
    select p.from_snapshot, p.to_snapshot, v.*
    from pairs p join {{ ref('stg_complaint_versions') }} v on v.snapshot_date = p.to_snapshot
)

select
    coalesce(a.from_snapshot, b.from_snapshot)                                          as from_snapshot,
    coalesce(a.to_snapshot, b.to_snapshot)                                              as to_snapshot,
    count(b.complaint_id)                                                               as complaints,
    count(*) filter (where a.complaint_id is null)                                      as added,
    count(*) filter (where b.complaint_id is null)                                      as removed,
    count(*) filter (where a.version_hash <> b.version_hash)                            as changed,
    count(*) filter (where a.company_response <> b.company_response)                    as response_changed,
    count(*) filter (where a.product <> b.product or a.issue <> b.issue)                as recategorized,
    count(*) filter (where a.company <> b.company)                                      as company_changed,
    count(*) filter (where a.version_hash = b.version_hash)                             as unchanged,
    '{{ model_checksum() }}'                                                            as _model_checksum
from before a
full outer join after b
    on b.to_snapshot = a.to_snapshot and b.complaint_id = a.complaint_id
group by all
{% endif %}
