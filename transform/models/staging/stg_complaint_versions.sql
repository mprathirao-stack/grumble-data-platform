-- Silver: every complaint as it looked in every snapshot, with a fingerprint of the fields that can
-- change after publication. Incremental: each run adds only snapshots it hasn't stored yet, which
-- includes older snapshots backfilled later (so the filter is "not stored yet", not "newer than").
{{ config(
    materialized = 'incremental',
    unique_key = ['complaint_id', 'snapshot_date'],
    incremental_strategy = 'delete+insert'
) }}

with snapshots as (
    select *
    from {{ source('bronze', 'complaints') }}
    {% if is_incremental() %}
    where _snapshot_date not in (select distinct snapshot_date from {{ this }})
    {% endif %}
)

select
    cast(complaint_id as bigint)                 as complaint_id,
    _snapshot_date                              as snapshot_date,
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
    md5(concat_ws('|',
        product, sub_product, issue, sub_issue, company, state, tags,
        company_response_to_consumer, company_public_response, timely_response
    ))                                          as version_hash
from snapshots
