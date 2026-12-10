-- Silver: complaints from the daily API pull, typed like stg_complaints, plus the time of day,
-- which only the API has. Empty until the first `grumble api` run.
{%- set api_columns = {
    'complaint_id': 'bigint', 'date_received': 'timestamptz', 'date_sent_to_company': 'date',
    'product': 'varchar', 'sub_product': 'varchar', 'issue': 'varchar', 'sub_issue': 'varchar',
    'company': 'varchar', 'state': 'varchar', 'company_response': 'varchar', 'timely': 'varchar',
    'submitted_via': 'varchar', 'tags': 'varchar', '_dlt_load_id': 'varchar',
} %}

select
    complaint_id,
    date_received                                              as received_at,
    -- the CFPB's dates are UTC dates (the bulk file agrees); the profile pins the session to UTC
    cast(date_received as date)                                as date_received,
    date_sent_to_company,
    -- people file in their own time zones; Eastern is the CFPB's own (Washington, DC)
    timezone('America/New_York', date_received)                as received_at_eastern,
    product,
    nullif(sub_product, '')                                    as sub_product,
    issue,
    nullif(sub_issue, '')                                      as sub_issue,
    company,
    nullif(state, '')                                          as state,
    submitted_via,
    company_response,
    company_response = 'In progress'                           as is_in_progress,
    timely = 'Yes'                                             as is_timely,
    to_timestamp(cast(_dlt_load_id as double))                 as pulled_at
from {{ optional_source('bronze_api', 'complaints', api_columns) }}
