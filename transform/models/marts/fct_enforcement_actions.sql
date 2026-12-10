-- Gold: one row per CFPB enforcement action, with the money ordered and how many complaint
-- companies it was matched to.
select
    a.action_id,
    a.action_title,
    a.filed_on,
    a.forum,
    a.status,
    a.is_closed,
    a.product_count,
    a.civil_penalty_usd,
    a.redress_usd,
    a.disgorgement_usd,
    count(b.company_key)                        as matched_companies,
    a.url
from {{ ref('stg_enforcement_actions') }} as a
left join {{ ref('bridge_enforcement_companies') }} as b using (action_id)
group by all
