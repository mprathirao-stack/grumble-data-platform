-- Silver: one row per change to a complaint, per copy of the bulk file (#32): "added" when it first
-- appears (every complaint in the first copy), "changed" when any published column differs from
-- the copy before, "removed" when it is gone (only complaint_id is set). Copies stored as change
-- files already hold exactly these rows; copies stored in full before that are compared with the
-- full copy before them here. A complaint's state in any copy is its newest row up to that copy,
-- unless that row says "removed": the macro complaints_as_of(day) gives it (post-hook below).
-- version_hash fingerprints the fields that can change after publication.
-- Reused as it is when the copies and its code are unchanged (macros/reuse_history.sql).
{{ config(post_hook="{{ create_complaints_as_of() }}") }}
{% if history_is_current() %}
select * from {{ this }}
{% else %}
{%- set columns = ['date_received', 'product', 'sub_product', 'issue', 'sub_issue',
    'company_public_response', 'company', 'state', 'zip_code', 'tags', 'submitted_via',
    'date_sent_to_company', 'company_response_to_consumer', 'timely_response'] -%}
{%- set kept = ['product', 'sub_product', 'issue', 'sub_issue', 'company', 'state', 'tags',
    'company_response_to_consumer', 'company_public_response', 'timely_response'] -%}
{%- set fulls = bronze_copies() | rejectattr('changes') | list -%}
{#- each part reads the lake itself: a shared CTE would hold every copy in memory at once #}
{%- set bronze = source('bronze', 'complaints') %}
with events as (
    -- change files: already one row per change
    select _change as change, complaint_id, _snapshot_date, {{ kept | join(', ') }}
    from {{ bronze }}
    where _change is not null
    {%- for copy in fulls %}

    union all
    {%- if loop.first %}
    -- the first copy: every complaint is new
    select 'added', complaint_id, _snapshot_date, {{ kept | join(', ') }}
    from {{ bronze }}
    where _snapshot_date = date '{{ copy.day }}'
    {%- else %}
    -- a copy stored in full: compared with the full copy before it
    select
        case when n.complaint_id is null then 'removed'
             when p.complaint_id is null then 'added'
             else 'changed' end,
        coalesce(n.complaint_id, p.complaint_id),
        date '{{ copy.day }}',
        {%- for c in kept %}
        n.{{ c }}{{ ',' if not loop.last }}
        {%- endfor %}
    -- each row's published columns as one 64-bit hash, so the join holds little per complaint
    from (
        select complaint_id, hash({{ columns | join(', ') }}) as row_hash, {{ kept | join(', ') }}
        from {{ bronze }} where _snapshot_date = date '{{ copy.day }}'
    ) n
    full outer join (
        select complaint_id, hash({{ columns | join(', ') }}) as row_hash
        from {{ bronze }} where _snapshot_date = date '{{ loop.previtem.day }}'
    ) p
        on n.complaint_id = p.complaint_id
    where n.complaint_id is null or p.complaint_id is null or n.row_hash <> p.row_hash
    {%- endif %}
    {%- endfor %}
)

select
    cast(complaint_id as bigint)                 as complaint_id,
    _snapshot_date                              as snapshot_date,
    change,
    product,
    nullif(sub_product, '')                     as sub_product,
    issue,
    nullif(sub_issue, '')                       as sub_issue,
    company,
    nullif(state, '')                           as state,
    nullif(tags, '')                            as tags,
    company_response_to_consumer                as company_response,
    nullif(company_public_response, '')         as company_public_response,
    timely_response = 'Yes'                     as is_timely,
    -- Fingerprint of everything that can change; two versions differ exactly when this differs.
    case when change <> 'removed' then md5(concat_ws('|',
        product, sub_product, issue, sub_issue, company, state, tags,
        company_response_to_consumer, company_public_response, timely_response
    )) end                                      as version_hash,
    '{{ model_checksum() }}'                    as _model_checksum,
    '{{ copies_key() }}'                        as _copies_key
from events
{% endif %}
