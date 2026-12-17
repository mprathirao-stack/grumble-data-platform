-- No amount counted under two actions filed on the same day, unless a reviewed correction covers it.
-- The CFPB sometimes announces several companies' orders in one text and uses it on each action's
-- page, so every company would be given the others' penalties. When this fails, read each order and
-- add a correction for the amounts that belong to another action ($1 penalties are left out: they
-- are common and real).
select a.filed_on, m.kind, m.usd, string_agg(distinct m.action_id, ', ') as actions
from {{ ref('stg_enforcement_amounts') }} as m
join {{ ref('stg_enforcement_actions') }} as a using (action_id)
where m.kind in ('civil_penalty', 'redress', 'disgorgement')
  and m.usd > 1
  and not m.is_suspended
  and not m.is_corrected
group by all
having count(distinct m.action_id) > 1
