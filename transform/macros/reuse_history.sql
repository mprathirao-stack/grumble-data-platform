{#- Rebuild a history model only when its input or its code changed (#52).

    agg_snapshot_changes and dim_complaint_history read every row of stg_complaint_versions (one
    row per complaint per weekly copy, 67.7 million rows at four copies) and take most of the
    build's time, but their input changes only when a weekly copy arrives. So each stores the
    checksum of its own SQL (_model_checksum), and a model is reused as it is when:
      - the table already exists and has that column;
      - the checksum matches this model's code (a code change always rebuilds it);
      - the snapshots it covers (snapshot_columns) are exactly the snapshots in
        stg_complaint_versions (a new or backfilled copy rebuilds it).
    Otherwise it is built from scratch as before. -#}

{% macro model_checksum() -%}
    {#- the graph is only there when dbt runs the model, not while it parses the project -#}
    {%- if execute -%}{{- graph.nodes[model.unique_id].checksum.checksum -}}{%- endif -%}
{%- endmacro %}

{% macro history_is_current(snapshot_columns) %}
    {% if not execute or flags.FULL_REFRESH %}{{ return(false) }}{% endif %}
    {% set existing = adapter.get_relation(this.database, this.schema, this.identifier) %}
    {% if existing is none %}{{ return(false) }}{% endif %}
    {% set columns = adapter.get_columns_in_relation(existing) | map(attribute='name') | list %}
    {% if '_model_checksum' not in columns %}{{ return(false) }}{% endif %}
    {% set check %}
        with stored as (
            select distinct snapshot_date as day from {{ ref('stg_complaint_versions') }}
        ),
        covered as (
            {% for column in snapshot_columns %}
            select distinct {{ column }} as day from {{ existing }} where {{ column }} is not null
            {% if not loop.last %}union{% endif %}
            {% endfor %}
        )
        select
            (select count(*) from (select day from stored except select day from covered)) = 0
            and (select count(*) from (select day from covered except select day from stored)) = 0
            and (select count(*) from {{ existing }}) > 0
            and (select bool_and(_model_checksum = '{{ model_checksum() }}') from {{ existing }})
    {% endset %}
    {{ return(run_query(check).columns[0].values()[0]) }}
{% endmacro %}
