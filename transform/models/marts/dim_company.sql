-- One row per company name as published. Credit bureaus are flagged because they receive most
-- complaints and would otherwise swamp every ranking.
select
    md5(c.company)                     as company_key,
    c.company                          as company_name,
    b.company is not null              as is_credit_bureau,
    min(c.date_received)               as first_complaint_date,
    max(c.date_received)               as last_complaint_date,
    count(*)                           as complaints_all_time
from {{ ref('stg_complaints') }} as c
left join {{ ref('credit_bureaus') }} as b on b.company = c.company
group by all
