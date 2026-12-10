# Résumé and LinkedIn text

Every number below comes from this repository's runs on the public CFPB data, as of December 2026.

## Résumé bullet

**Short (one line):**

> Built Grumble, an open-source data platform for 19.7 million CFPB complaints: an Iceberg lake, a
> dbt warehouse with 75 data tests, and a daily Airflow run that publishes only when every test passes.

**Longer (projects section):**

> **Grumble** (open source, Python · dlt · Apache Iceberg · DuckDB · dbt · Airflow · marimo)
> - Designed a medallion lake and a star-schema warehouse in which every published number traces
>   back to a downloaded file and an Iceberg commit; four copies of the file (67.7 million rows) are
>   registered in Iceberg without rewriting them.
> - Kept the history the CFPB does not: a type 2 history of every complaint, built from weekly
>   copies and Internet Archive backfills, showed 744,811 complaints changed and 90,113 removed in a
>   year.
> - Reconciled two sources complaint by complaint: all 624,255 complaints received over four weeks
>   matched between the API and the bulk file on date and company response.
> - Turned the CFPB's 386 enforcement actions into checked records, matching 215 of them to
>   complaint companies after review; a data test caught a typo in the CFPB's own data ("$950,000
>   million" where the court's order says $950,000).
> - Ran it as a service: a daily Airflow run from released code only, two service-level objectives
>   on a public status page, postmortems for real incidents, and a cold archive on Google Drive.
> - Tested it end to end: 75 dbt data tests, 106 Python tests, 4 Airflow tests and 17 browser tests,
>   with a data contract that fails CI when the pipeline and the site drift apart.

## LinkedIn "Featured" blurb

> **Grumble: an open data platform for CFPB complaints**
> The CFPB publishes 19.7 million consumer complaints, but its file changes after publication and
> old versions disappear. I built a platform that keeps those versions, checks the daily API
> against the bulk file complaint by complaint, and publishes new data only when all 75 data tests
> pass. A daily Airflow run keeps it current, and a public status page shows every run, including
> the ones that fail. It is built with open-source tools: dlt, Apache Iceberg, DuckDB, dbt, Airflow
> and marimo.
