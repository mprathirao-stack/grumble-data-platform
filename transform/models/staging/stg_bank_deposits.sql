-- Silver: every active FDIC-insured bank with its total deposits in dollars, as of the quarter-end
-- the FDIC reports. Empty until the first `grumble fdic` run.
{%- set columns = {
    'CERT': 'integer', 'NAME': 'varchar', 'DEP': 'bigint', 'NAMEHCR': 'varchar',
    'RSSDHCR': 'varchar', 'REPDTE': 'varchar', 'STALP': 'varchar', '_copy_date': 'date',
} %}

select
    CERT                                         as fdic_cert,
    NAME                                         as bank_name,
    nullif(trim(NAMEHCR), '')                    as holding_company,
    nullif(nullif(trim(RSSDHCR), ''), '0')       as holding_company_rssd,
    DEP * 1000                                   as deposits_usd,
    strptime(REPDTE, '%m/%d/%Y')::date           as as_of,
    STALP                                        as state,
    _copy_date                                   as copy_date
from {{ optional_source('bronze_fdic', 'institutions', columns) }}
where DEP is not null
