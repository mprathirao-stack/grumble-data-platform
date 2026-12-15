-- Gold: type 2 slowly changing dimension. One row per version of a complaint: a new row starts
-- whenever its fingerprint changes between copies. valid_from is the first copy that showed the
-- version; valid_to is the copy that showed something else (null while it is current).
-- Built from the stored changes rather than a dbt snapshot, so backfilled history keeps its real
-- dates. Reused as it is when its input and code are unchanged (macros/reuse_history.sql, #52).
{% if history_is_current() %}
select * from {{ this }}
{% else %}
with present as (
    select * from {{ ref('stg_complaint_changes') }}
    where change <> 'removed'
),

ordered as (
    select
        *,
        lag(version_hash) over (partition by complaint_id order by snapshot_date) as previous_hash
    from present
),

-- a change to a column outside the fingerprint (a ZIP code, say) is not a new version
starts as (
    select * from ordered
    where previous_hash is null or previous_hash <> version_hash
),

latest as (
    select max(snapshot_date) as snapshot_date from {{ ref('stg_copies') }}
),

-- the last copy that still had the complaint: the newest copy, unless its last change removed it
last_seen as (
    select
        e.complaint_id,
        case when e.last_change = 'removed' then c.previous_snapshot
             else (select snapshot_date from latest) end                   as last_seen
    from (
        select complaint_id, arg_max(change, snapshot_date) as last_change,
               max(snapshot_date) as last_date
        from {{ ref('stg_complaint_changes') }}
        group by complaint_id
    ) e
    join {{ ref('stg_copies') }} c on c.snapshot_date = e.last_date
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
    '{{ model_checksum() }}'                                          as _model_checksum,
    '{{ copies_key() }}'                                              as _copies_key
from starts
join last_seen using (complaint_id)
cross join latest
{% endif %}
