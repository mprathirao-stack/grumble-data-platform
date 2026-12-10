-- No single penalty or redress amount above $3 billion, unless a reviewed correction covers it.
-- The largest the CFPB has stated is about $2.7 billion (PGX Holdings' redress judgment, 2023).
-- Climb Credit's page said "$950,000 million" for a $950,000 penalty: this test caught it. When it
-- fails, read the action's order, then add a correction or raise the limit with the reason here.
select action_id, kind, reported_usd, sentence
from {{ ref('stg_enforcement_amounts') }}
where kind in ('civil_penalty', 'redress')
  and usd > 3000000000
