{#- A source that may not exist yet (the API pull is optional). Renders the source when its table
    is there, and otherwise an empty select with the same column names, so downstream models build
    with no rows instead of failing. -#}
{% macro optional_source(source_name, table_name, empty_columns) %}
  {%- set src = source(source_name, table_name) -%}
  {%- set relation = adapter.get_relation(src.database, src.schema, src.identifier) if execute else none -%}
  {%- if relation is not none -%}
    {{ src }}
  {%- else -%}
    (select {% for name, type in empty_columns.items() %}cast(null as {{ type }}) as {{ name }}{{ "," if not loop.last }} {% endfor %} where false)
  {%- endif -%}
{% endmacro %}
