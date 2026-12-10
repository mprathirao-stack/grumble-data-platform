-- Gold: the API pull against the newest bulk file, one row per day received. Both come from the
-- same CFPB database, so on days both cover they should agree complaint for complaint.
with api as (
    select complaint_id, date_received, company_response from {{ ref('stg_api_complaints') }}
),

bulk as (
    select complaint_id, date_received, company_response, snapshot_date
    from {{ ref('stg_complaints') }}
    -- only the days the API pull covers, and only days the bulk file was published after
    where date_received >= (select min(date_received) from api)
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
where coalesce(b.date_received, a.date_received) < (select max(snapshot_date) from {{ ref('stg_complaints') }})
group by 1
