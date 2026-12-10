-- Gold: which complaint companies each enforcement action covers. One row per action and company,
-- from the accepted rows of the reviewed match table (enforcement_company_matches). An action can
-- cover several companies (a bank and its parent), and a company can face several actions.
select
    m.action_id,
    c.company_key,
    c.company_name,
    -- 'exact' when any of the action's parties matched the company exactly, else 'candidate'
    max(m.method)                               as match_method
from {{ ref('enforcement_company_matches') }} as m
join {{ ref('stg_enforcement_actions') }} as a on a.action_id = m.action_id
join {{ ref('dim_company') }} as c on c.company_name = m.company_name
where m.decision = 'accept'
group by all
