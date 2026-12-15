-- Gold: what changed between each pair of consecutive copies of the bulk file.
-- Reused as it is when its input and code are unchanged (macros/reuse_history.sql, #52).
{% if history_is_current() %}
select * from {{ this }}
{% else %}
-- each change next to the complaint's state in the copy before (its previous change); a
-- "changed" row always follows the row that set that state, never a removal
with events as (
    select
        *,
        lag(version_hash) over w        as previous_hash,
        lag(company_response) over w    as previous_response,
        lag(product) over w             as previous_product,
        lag(issue) over w               as previous_issue,
        lag(company) over w             as previous_company
    from {{ ref('stg_complaint_changes') }}
    window w as (partition by complaint_id order by snapshot_date)
),

per_copy as (
    select
        snapshot_date,
        count(*) filter (where change = 'added')                                     as added,
        count(*) filter (where change = 'removed')                                   as removed,
        count(*) filter (where change = 'changed' and version_hash <> previous_hash) as changed,
        count(*) filter (where change = 'changed' and company_response <> previous_response)
                                                                                     as response_changed,
        count(*) filter (where change = 'changed'
                           and (product <> previous_product or issue <> previous_issue))
                                                                                     as recategorized,
        count(*) filter (where change = 'changed' and company <> previous_company)   as company_changed
    from events
    group by snapshot_date
)

select
    copies.previous_snapshot                                                as from_snapshot,
    copies.snapshot_date                                                    as to_snapshot,
    copies.complaints,
    coalesce(per_copy.added, 0)                                             as added,
    coalesce(per_copy.removed, 0)                                           as removed,
    coalesce(per_copy.changed, 0)                                           as changed,
    coalesce(per_copy.response_changed, 0)                                  as response_changed,
    coalesce(per_copy.recategorized, 0)                                     as recategorized,
    coalesce(per_copy.company_changed, 0)                                   as company_changed,
    -- in both copies with the same fingerprint
    before.complaints - coalesce(per_copy.removed, 0) - coalesce(per_copy.changed, 0)
                                                                            as unchanged,
    '{{ model_checksum() }}'                                                as _model_checksum,
    '{{ copies_key() }}'                                                    as _copies_key
from {{ ref('stg_copies') }} copies
join {{ ref('stg_copies') }} before on before.snapshot_date = copies.previous_snapshot
left join per_copy on per_copy.snapshot_date = copies.snapshot_date
{% endif %}
