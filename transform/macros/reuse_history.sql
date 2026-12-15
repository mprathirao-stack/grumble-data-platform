{#- Rebuild a history model only when its input or its code changed (#52).

    The history models read every change to every complaint and take most of the build's time,
    but their input changes only when a new copy of the bulk file arrives. So each stores the
    checksum of its own SQL (_model_checksum) and the fingerprint of the copies it was built from
    (_copies_key, macros/copies.sql), and a model is reused as it is when:
      - the table already exists and has both columns, and rows;
      - the checksum matches this model's code (a code change always rebuilds it);
      - the copies' fingerprint matches (a new or backfilled copy, or a change to
        stg_complaint_changes, rebuilds it).
    Otherwise it is built from scratch. -#}

{% macro model_checksum() -%}
    {#- the graph is only there when dbt runs the model, not while it parses the project -#}
    {%- if execute -%}{{- graph.nodes[model.unique_id].checksum.checksum -}}{%- endif -%}
{%- endmacro %}

{% macro history_is_current() %}
    {% if not execute or flags.FULL_REFRESH %}{{ return(false) }}{% endif %}
    {% set existing = adapter.get_relation(this.database, this.schema, this.identifier) %}
    {% if existing is none %}{{ return(false) }}{% endif %}
    {% set columns = adapter.get_columns_in_relation(existing) | map(attribute='name') | list %}
    {% if '_model_checksum' not in columns or '_copies_key' not in columns %}{{ return(false) }}{% endif %}
    {% set check %}
        select
            (select count(*) from {{ existing }}) > 0
            and (select bool_and(_model_checksum = '{{ model_checksum() }}'
                                 and _copies_key = '{{ copies_key() }}') from {{ existing }})
    {% endset %}
    {{ return(run_query(check).columns[0].values()[0]) }}
{% endmacro %}
