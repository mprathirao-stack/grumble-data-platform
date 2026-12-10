{{ config(severity='warn') }}
-- The CFPB flags its own data as stale or as having a known issue; warn when the newest pull said so.
{%- set status_columns = {'pulled_at': 'timestamptz', 'is_data_stale': 'boolean', 'has_data_issue': 'boolean'} %}
select *
from {{ optional_source('bronze_api', 'api_status', status_columns) }}
where pulled_at = (select max(pulled_at) from {{ optional_source('bronze_api', 'api_status', status_columns) }})
  and (is_data_stale or has_data_issue)
