-- Gold: type 2 slowly changing dimension. One row per version of a complaint: a new row starts
-- whenever its fingerprint changes between snapshots. valid_from is the first snapshot that showed
-- the version; valid_to is the snapshot that showed something else (null while it is current).
-- Built from stored snapshots rather than a dbt snapshot, so backfilled history keeps its real dates.
-- Reused as it is when its input and code are unchanged (macros/reuse_history.sql, #52).
{% if history_is_current(['valid_from', 'valid_to', 'last_seen']) %}
select * from {{ this }}
{% else %}
with ordered as (
    select
        *,
        lag(version_hash) over w      as previous_hash,
        lag(snapshot_date) over w     as previous_snapshot
    from {{ ref('stg_complaint_versions') }}
    window w as (partition by complaint_id order by snapshot_date)
),

starts as (
    select * from ordered
    where previous_hash is null or previous_hash <> version_hash
),

latest as (
    select max(snapshot_date) as snapshot_date from {{ ref('stg_complaint_versions') }}
),

last_seen as (
    select complaint_id, max(snapshot_date) as last_seen
    from {{ ref('stg_complaint_versions') }}
    group by complaint_id
)

select
    starts.complaint_id,
    starts.snapshot_date                                              as valid_from,
    lead(starts.snapshot_date) over (
        partition by starts.complaint_id order by starts.snapshot_date
    )                                                                 as valid_to,
    row_number() over (
        partition by starts.complaint_id order by starts.snapshot_date
    )                                                                 as version,
    starts.product,
    starts.sub_product,
    starts.issue,
    starts.sub_issue,
    starts.company,
    starts.state,
    starts.tags,
    starts.company_response,
    starts.company_public_response,
    starts.is_timely,
    starts.version_hash,
    last_seen.last_seen,
    -- Gone from the newest file: the CFPB removed it (or it was withdrawn).
    last_seen.last_seen < latest.snapshot_date                        as is_removed,
    '{{ model_checksum() }}'                                          as _model_checksum
from starts
join last_seen using (complaint_id)
cross join latest
{% endif %}
