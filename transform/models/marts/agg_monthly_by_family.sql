-- Complaints per month and product family, with credit bureaus split out. Feeds the web app.
select
    d.month_start,
    p.product_family,
    co.is_credit_bureau,
    count(*)                                   as complaints,
    count(*) filter (where f.is_timely)        as timely,
    count(*) filter (where f.is_closed_with_relief) as closed_with_relief
from {{ ref('fct_complaints') }} as f
join {{ ref('dim_date') }} as d on d.date_day = f.date_received
join {{ ref('dim_product') }} as p using (product_key)
join {{ ref('dim_company') }} as co using (company_key)
group by all
