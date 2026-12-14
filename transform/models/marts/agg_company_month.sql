-- Complaints per company and month. Feeds the study of complaints before enforcement actions.
select
    d.month_start,
    f.company_key,
    count(*) as complaints
from {{ ref('fct_complaints') }} as f
join {{ ref('dim_date') }} as d on d.date_day = f.date_received
group by all
