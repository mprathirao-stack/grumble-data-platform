{#- Tests for the complaint history (silver versions and the type 2 dimension). -#}

{% test unique_combination(model, columns) %}
select {{ columns | join(', ') }}
from {{ model }}
group by all
having count(*) > 1
{% endtest %}

{#- A type 2 dimension: versions never overlap, and each entity has exactly one current row. -#}
{% test scd2_valid(model, key, valid_from, valid_to) %}
with checks as (
    select {{ key }},
           count(*) filter (where {{ valid_to }} is null) as current_rows,
           count(*) filter (where {{ valid_to }} is not null and {{ valid_to }} <= {{ valid_from }})
               as backwards_rows
    from {{ model }}
    group by {{ key }}
)
select * from checks where current_rows <> 1 or backwards_rows > 0
{% endtest %}

{#- Every complaint in the newest snapshot has one version row for that snapshot, and no more.
    Compared only when compare_model comes from that same snapshot: on most days it is built from
    the newer same-day copy, which the weekly history does not hold. -#}
{% test latest_snapshot_matches(model, compare_model) %}
with newest as (select max(snapshot_date) as day from {{ model }})
select 1
where (select max(snapshot_date) from {{ compare_model }}) = (select day from newest)
  and (select count(*) from {{ model }} where snapshot_date = (select day from newest))
   != (select count(*) from {{ compare_model }})
{% endtest %}
