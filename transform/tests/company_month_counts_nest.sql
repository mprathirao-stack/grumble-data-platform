-- Rows where the counts don't nest: timely responses are a subset of responses, which are a subset
-- of complaints. Any row returned fails the test.
select *
from {{ ref('agg_company_month') }}
where not (timely <= with_response and with_response <= complaints)
