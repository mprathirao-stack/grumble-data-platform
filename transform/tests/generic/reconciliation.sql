{#- Reconciliation tests: no rows may be lost or duplicated between layers. -#}

{% test row_count_matches(model, compare_model) %}
select 1
where (select count(*) from {{ model }}) != (select count(*) from {{ compare_model }})
{% endtest %}

{% test total_matches(model, column, compare_model) %}
select 1
where (select sum({{ column }}) from {{ model }}) != (select count(*) from {{ compare_model }})
{% endtest %}
