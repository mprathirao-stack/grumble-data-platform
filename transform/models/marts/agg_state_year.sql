-- Complaints per state and year, with and without the three credit bureaus, and the state's
-- population that year. Only years with a Census estimate; the rate is per 100,000 people.
with complaints as (
    select
        f.state,
        year(f.date_received)                                as year,
        count(*)                                             as complaints,
        count(*) filter (where not c.is_credit_bureau)       as complaints_not_bureaus
    from {{ ref('fct_complaints') }} as f
    join {{ ref('dim_company') }} as c using (company_key)
    where f.state is not null
    group by all
)

select
    p.state,
    p.state_name,
    p.year,
    p.population,
    coalesce(c.complaints, 0)                                          as complaints,
    coalesce(c.complaints_not_bureaus, 0)                              as complaints_not_bureaus,
    round(1e5 * coalesce(c.complaints, 0) / p.population, 1)           as per_100k,
    round(1e5 * coalesce(c.complaints_not_bureaus, 0) / p.population, 1) as per_100k_not_bureaus
from {{ ref('stg_state_population') }} as p
left join complaints as c using (state, year)
