-- Complaints per company and month, with how many got a response and how many of those were
-- timely. Feeds the company pages and the study of complaints before enforcement actions.
select
    d.month_start,
    f.company_key,
    count(*)                              as complaints,
    count(f.is_timely)                    as with_response,
    count(*) filter (where f.is_timely)   as timely
from {{ ref('fct_complaints') }} as f
join {{ ref('dim_date') }} as d on d.date_day = f.date_received
group by all
