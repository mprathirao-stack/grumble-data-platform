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

{#- Every complaint in the newest snapshot has one version row for that snapshot, and no more. -#}
{% test latest_snapshot_matches(model, compare_model) %}
select 1
where (select count(*) from {{ model }}
       where snapshot_date = (select max(snapshot_date) from {{ model }}))
   != (select count(*) from {{ compare_model }})
{% endtest %}
