-- Silver: one row per CFPB enforcement action, with the money ordered summed by kind.
-- Amounts come from stg_enforcement_amounts (corrections applied); suspended amounts are left out,
-- because they were ordered but are not expected to be paid. Empty until the first
-- `grumble enforcement` run.
{%- set action_columns = {
    'slug': 'varchar', 'url': 'varchar', 'company': 'varchar', 'filed_on': 'date',
    'forum': 'varchar', 'court': 'varchar', 'docket_number': 'varchar', 'status': 'varchar',
    'products': 'varchar[]', 'documents': 'struct(title varchar, url varchar)[]',
    'fetched_at': 'timestamptz',
} %}

with actions as (
    select * from {{ optional_source('bronze_enforcement', 'actions', action_columns) }}
),

money as (
    select
        action_id,
        sum(usd) filter (where kind = 'civil_penalty')  as civil_penalty_usd,
        sum(usd) filter (where kind = 'redress')        as redress_usd,
        sum(usd) filter (where kind = 'disgorgement')   as disgorgement_usd
    from {{ ref('stg_enforcement_amounts') }}
    where not is_suspended
    group by action_id
)

select
    a.slug                                      as action_id,
    a.company                                   as action_title,
    a.filed_on,
    a.forum,
    a.court,
    a.docket_number,
    a.status,
    a.status = 'Expired/Terminated/Dismissed'   as is_closed,
    len(a.products)                             as product_count,
    len(a.documents)                            as document_count,
    coalesce(m.civil_penalty_usd, 0)            as civil_penalty_usd,
    coalesce(m.redress_usd, 0)                  as redress_usd,
    coalesce(m.disgorgement_usd, 0)             as disgorgement_usd,
    a.url,
    a.fetched_at
from actions as a
left join money as m on m.action_id = a.slug
