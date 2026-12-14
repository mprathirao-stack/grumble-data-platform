-- Silver: the current state of every complaint, typed and cleaned, from the newest copy of the
-- bulk file. The lake keeps a full copy weekly; the daily run also keeps a same-day copy
-- (data/check, `grumble check`). When that copy is newer, the current state comes from it, so the
-- site's headline numbers are as fresh as the day's file; the history (stg_complaint_versions)
-- stays weekly. `grumble build` sets check_copy when the copy exists.
with lake as (
    select *
    from {{ source('bronze', 'complaints') }}
    where _snapshot_date = (select max(_snapshot_date) from {{ source('bronze', 'complaints') }})
),

{% if var('check_copy', false) -%}
same_day as (
    select *
    from read_parquet('{{ env_var('CFPB_DATA_DIR', 'data-dev') }}/check/complaints/*/complaints.parquet')
),

latest as (
    select * from same_day
    where (select max(_snapshot_date) from same_day) > (select max(_snapshot_date) from lake)
    union all by name
    select * from lake
    where (select max(_snapshot_date) from same_day) <= (select max(_snapshot_date) from lake)
)
{%- else -%}
latest as (select * from lake)
{%- endif %}

select
    cast(complaint_id as bigint)                      as complaint_id,
    cast(date_received as date)                       as date_received,
    cast(date_sent_to_company as date)                as date_sent_to_company,
    date_diff('day', cast(date_received as date), cast(date_sent_to_company as date))
                                                      as days_to_company,
    product,
    nullif(sub_product, '')                           as sub_product,
    issue,
    nullif(sub_issue, '')                             as sub_issue,
    company,
    nullif(state, '')                                 as state,
    -- the CFPB publishes 5 digits, 3 digits + "XX" for small areas, or nothing
    case when regexp_matches(zip_code, '^[0-9]{5}$') then zip_code end
                                                      as zip5,
    case when regexp_matches(zip_code, '^[0-9]{3}') then left(zip_code, 3) end
                                                      as zip3,
    coalesce(tags like '%Older American%', false)     as is_older_american,
    coalesce(tags like '%Servicemember%', false)      as is_servicemember,
    submitted_via,
    company_response_to_consumer                      as company_response,
    company_response_to_consumer = 'In progress'      as is_in_progress,
    company_response_to_consumer in (
        'Closed with monetary relief', 'Closed with non-monetary relief', 'Closed with relief'
    )                                                 as is_closed_with_relief,
    timely_response = 'Yes'                           as is_timely,
    nullif(company_public_response, '')               as company_public_response,
    _snapshot_date                                    as snapshot_date
from latest
