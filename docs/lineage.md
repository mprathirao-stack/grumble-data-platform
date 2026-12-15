# Lineage in OpenLineage, shown in OpenMetadata

A data platform has to answer two questions about every table: what was it built from, and who
answers for it. Grumble's dbt project already knows both. The SQL says which tables feed which,
and each mart's spec names an owner (see [table specs](table-specs.md)). This card (#67) writes
that knowledge down in [OpenLineage](https://openlineage.io), the open standard for lineage
events. It then loads the events into [OpenMetadata](https://open-metadata.org), an open-source
data catalog, so the lineage can be browsed and searched.

![dim_product in OpenMetadata: its description with the spec, the owner team, and its columns](img/openmetadata-table.png)

## How it works

1. **dbt.** After a build, `grumble lineage` reads dbt's own record of the run (`manifest.json`
   and `run_results.json`) with `openlineage-dbt` and writes one event per step to
   `<data>/lineage/dbt-<time>.jsonl`. A model's events name its inputs and its output table. They
   also carry the output's columns and, for each column, the source columns it came from.
   [`lineage.py`](../src/grumble/lineage.py) adds two things dbt leaves out: the spec's owner, and
   one fixed namespace (`duckdb://grumble`) for every table. It also replaces the local data
   folder in the compiled SQL with `<data>`, so no machine path leaves the build.
2. **Airflow.** The OpenLineage provider is installed with Airflow. When a transport is configured,
   Airflow sends a START and a COMPLETE event for each task. A test runs a small DAG through
   `airflow dags test` with events going to a file and checks them
   ([`test_openlineage.py`](../orchestration/tests/test_openlineage.py)).
3. **OpenMetadata.** [`openmetadata.py`](../src/grumble/openmetadata.py) prepares a running
   OpenMetadata and loads the events into it:
   - It creates the team "Grumble maintainers" and a database service named `grumble`, and turns on
     OpenMetadata's OpenLineage endpoint, which creates tables it hasn't seen.
   - It sends the COMPLETE events to that endpoint in batches. OpenMetadata reports the result for
     each event.
   - It writes each table's spec into its description (grain, freshness, owner, used by) and sets
     the owner team where the spec names it.
   - It checks the result: every model in the catalog, owners set, column lineage present. If any
     of these fails, the job fails.

## Where it runs

OpenMetadata runs in CI only, like Spark: the `openmetadata` workflow
([`openmetadata.yml`](../.github/workflows/openmetadata.yml)) starts OpenMetadata 2.1.1 from its
own Docker Compose file. It builds the fixture warehouse, loads it with the steps above, and takes
the screenshots on this page with Playwright. The workflow runs on changes to the lineage code, the
dbt project or itself, and on request. Decision [D46](decisions.md) gives the reasons.

`grumble lineage` runs anywhere, after any build, and needs only the optional `lineage` dependency
group (`uv sync --group lineage`).

## What the CI run showed

From the run on the fixture build (two small copies of the bulk file):

| | Count |
|---|---|
| OpenLineage events from the dbt build (START and COMPLETE) | 118 |
| COMPLETE events | 59 |
| Events with column lineage | 21 |
| dbt models | 23 |
| Models found as tables in OpenMetadata | 23 |
| Tables with an owner team | 17 |
| Tables with column lineage upstream | 12 |
| Column-to-column lineage entries on those tables | 78 |

OpenMetadata created 29 lineage edges from the 59 events: 15 fully, 2 in part, and 37 skipped
without a reason given. Five events failed, all for the same reason: their input is a source table the
fixture never fills (the API pull, enforcement actions, bank and census data). OpenMetadata creates
a table only from an event that lists its columns, and no build there wrote those tables. The
bronze complaints table, which the fixture does fill, appears with its 21 columns.
Of the 23 models, 17 have specs that name the team; the other six have no spec, so they have no
owner.

![fct_complaints' lineage: the bronze table, stg_complaints, then the marts built on it](img/openmetadata-lineage.png)

The column layer shows which source column each column was built from:

![The same lineage, column by column](img/openmetadata-columns.png)

## Two things OpenMetadata wanted

- **Only fields it knows.** OpenMetadata 2.1.1 refuses an event with any field its schema doesn't
  list, and answers only "Invalid request format". dbt's events carry newer fields: the SQL
  dialect, the kind of transformation on each column's sources, nested schema fields. So
  `openmetadata.trim` cuts each event down to the listed fields before sending it, and a test checks
  the result. The file from `grumble lineage` keeps the full events.
- **Times in milliseconds.** With dbt's microsecond times, the trimmed events were still refused;
  rounded to the millisecond (`openmetadata.millis`), they were accepted.

## Turning it on for the daily run

Production's Airflow has the provider but no transport, so it sends nothing. To send its task events
to an OpenMetadata server, set two settings in the service's environment:

```
AIRFLOW__OPENLINEAGE__NAMESPACE=grumble
AIRFLOW__OPENLINEAGE__TRANSPORT={"type": "http", "url": "<OpenMetadata URL>", "endpoint": "api/v1/openlineage/lineage", "auth": {"type": "api_key", "apiKey": "<bot token>"}}
```

Then run `grumble lineage` after the build in the same run, with `openmetadata.py` pointed at that
server. One limit: the daily DAG's tasks don't declare their input and output datasets, so Airflow's
events would show the runs and their timing but no tables. The table lineage comes from dbt.

## What's next

- Declare inlets and outlets on the DAG's tasks, so Airflow's events name the files they read and
  write.
- Columns for the sources, from the bronze files' own schemas, so the lineage starts at the raw data
  for every source and not only the complaints table.
