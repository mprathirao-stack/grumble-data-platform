{#- The copies of the bulk file in the lake, and how each is stored (#32).

    The first copy is stored in full; each later one as its changes (a _change column of "added",
    "changed" or "removed"). Copies stored in full before change files existed stay full, and full
    copies always come before change files: the bronze step refuses anything else. -#}

{#- Every copy, oldest first: [{'day': 'YYYY-MM-DD', 'changes': bool}]. Empty while parsing. -#}
{% macro bronze_copies() %}
    {% if not execute %}{{ return([]) }}{% endif %}
    {% set query %}
        select _snapshot_date::varchar as day, bool_or(_change is not null) as changes
        from {{ source('bronze', 'complaints') }}
        group by 1 order by 1
    {% endset %}
    {% set copies = [] %}
    {% set seen = namespace(changes=false) %}
    {% for row in run_query(query).rows %}
        {% if seen.changes and not row[1] %}
            {{ exceptions.raise_compiler_error("copy " ~ row[0] ~ " is stored in full after copies stored as changes") }}
        {% endif %}
        {% set seen.changes = seen.changes or row[1] %}
        {% do copies.append({'day': row[0], 'changes': row[1]}) %}
    {% endfor %}
    {{ return(copies) }}
{% endmacro %}

{#- The newest copy stored in full: the current state is it plus every change file after it. -#}
{% macro last_full_copy() %}
    {% set fulls = bronze_copies() | rejectattr('changes') | list %}
    {{ return(fulls[-1].day if fulls else '0001-01-01') }}
{% endmacro %}

{#- A short fingerprint of the copies and of the code of the model that reads them: a history
    model built from the same fingerprint is reused as it is (macros/reuse_history.sql). -#}
{% macro copies_key() %}
    {% if not execute %}{{ return('') }}{% endif %}
    {% set parts = [] %}
    {% for c in bronze_copies() %}{% do parts.append(c.day ~ (':c' if c.changes else ':f')) %}{% endfor %}
    {% for node in graph.nodes.values() if node.name == 'stg_complaint_changes' %}
        {% do parts.append(node.checksum.checksum) %}
    {% endfor %}
    {{ return(local_md5(parts | join(','))) }}
{% endmacro %}
