{#- complaints_as_of(day): every complaint as it was in the copy of `day`, from the changes
    (stg_complaint_changes). A table macro in the warehouse, for the findings report and anyone
    querying it: select * from silver.complaints_as_of(date '2026-10-21'). -#}
{% macro create_complaints_as_of() %}
create or replace macro {{ this.schema }}.complaints_as_of(day) as table
select * exclude (change, _model_checksum, _copies_key) replace (day as snapshot_date)
from {{ this }}
where snapshot_date <= day
qualify row_number() over (partition by complaint_id order by snapshot_date desc) = 1
    and change <> 'removed'
{% endmacro %}
