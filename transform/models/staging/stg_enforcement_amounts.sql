-- Silver: one row per dollar amount stated in an enforcement action's text, with the reviewed
-- corrections from the enforcement_amount_corrections seed applied.
{%- set amount_columns = {
    'slug': 'varchar',
    'amounts': 'struct(kind varchar, usd bigint, suspended boolean, sentence varchar)[]',
} %}

with amounts as (
    select slug as action_id, unnest(amounts, recursive := true), generate_subscripts(amounts, 1) as amount_number
    from {{ optional_source('bronze_enforcement', 'actions', amount_columns) }}
)

select
    a.action_id,
    a.amount_number,
    a.kind,
    a.usd                                       as reported_usd,
    coalesce(c.corrected_usd, a.usd)            as usd,
    c.action_id is not null                     as is_corrected,
    a.suspended                                 as is_suspended,
    a.sentence
from amounts as a
left join {{ ref('enforcement_amount_corrections') }} as c
    on c.action_id = a.action_id and c.kind = a.kind and c.reported_usd = a.usd
