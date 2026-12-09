-- Gold fact: one row per complaint with keys to the dimensions and the measures we report on.
select
    c.complaint_id,
    c.date_received,
    c.date_sent_to_company,
    md5(c.company)            as company_key,
    md5(c.product)            as product_key,
    c.sub_product,
    c.issue,
    c.sub_issue,
    c.state,
    c.zip3,
    c.submitted_via,
    c.company_response,
    c.company_public_response,
    c.is_in_progress,
    c.is_closed_with_relief,
    c.is_timely,
    c.is_older_american,
    c.is_servicemember,
    c.days_to_company
from {{ ref('stg_complaints') }} as c
