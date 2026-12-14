-- Gold: the API pull against the bulk file, one row per day received. Both come from the same CFPB
-- database, so on days both cover they should agree complaint for complaint, if both were taken the
-- same day. stg_complaints is the newest copy of the file: the same-day copy (data/check) when the
-- run has one, else the lake's newest.
{%- set status_columns = {'received_from': 'varchar', '_dlt_load_id': 'varchar'} %}
with latest_pull as (
    -- the newest pull, and the first day it covers in full: it asks for complaints from
    -- received_from in Eastern time, so that UTC day is only partly in it
    select to_timestamp(cast(_dlt_load_id as double))  as pulled_at,
           cast(received_from as date) + 1            as first_whole_day
    from {{ optional_source('bronze_api', 'api_status', status_columns) }}
    order by pulled_at desc
    limit 1
),

api as (
    -- only what the newest pull returned: the API table is merged across pulls, so it still holds
    -- complaints an earlier pull saw and the CFPB has since removed
    select complaint_id, date_received, company_response
    from {{ ref('stg_api_complaints') }}
    where pulled_at = (select pulled_at from latest_pull)
      and date_received >= (select first_whole_day from latest_pull)
),

copy as (
    -- the newest copy of the bulk file: the same-day copy when there is one (see stg_complaints)
    select complaint_id, date_received, company_response, snapshot_date
    from {{ ref('stg_complaints') }}
),

bulk as (
    select *
    from copy
    -- only the days the API pull covers in full, and only days the bulk file was published after
    where date_received >= (select first_whole_day from latest_pull)
      and date_received < snapshot_date
)

select
    coalesce(b.date_received, a.date_received)                                  as date_received,
    count(*) filter (where a.complaint_id is not null and b.complaint_id is not null)
                                                                                as in_both,
    count(*) filter (where b.complaint_id is null)                              as api_only,
    count(*) filter (where a.complaint_id is null)                              as bulk_only,
    count(*) filter (where a.date_received <> b.date_received)                  as date_mismatch,
    count(*) filter (where a.company_response <> b.company_response)            as response_differs
from api a
full outer join bulk b using (complaint_id)
-- API rows newer than the bulk file have nothing to be compared with
where coalesce(b.date_received, a.date_received) < (select max(snapshot_date) from copy)
group by 1
