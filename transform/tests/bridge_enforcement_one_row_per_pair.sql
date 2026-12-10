-- bridge_enforcement_companies has one row per action and company.
select action_id, company_key, count(*) as rows
from {{ ref('bridge_enforcement_companies') }}
group by all
having count(*) > 1
