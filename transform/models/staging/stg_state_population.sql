-- Silver: each state's population on July 1 of each year, from the Census Bureau's newest vintage,
-- with its postal code. Empty until the first `grumble census` run.
{%- set columns = {
    'state_fips': 'varchar', 'state_name': 'varchar', 'year': 'integer', 'population': 'bigint',
    '_vintage': 'varchar',
} %}

select
    s.state,
    p.state_name,
    p.year,
    p.population,
    p._vintage as vintage
from {{ optional_source('bronze_census', 'state_population', columns) }} as p
join {{ ref('us_states') }} as s on s.state_fips = p.state_fips
