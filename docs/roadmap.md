# Roadmap

Grumble ingests every public CFPB consumer complaint (about 19.7 million rows, updated daily), keeps
the history the CFPB doesn't, models it into a tested warehouse and publishes a fast, free website.
The question it works toward: **do complaints against a company rise before the CFPB takes action?**

Decisions and their reasons are in the [decision log](decisions.md); this page is the what and when.

## The question and its limits

- Complaints are not a statistical sample (the CFPB says so). Companies are compared only after
  normalising (share of a company's own history, or per dollar of deposits), never by raw counts.
- Any "rise before enforcement" finding is a correlation, and the site says so next to it.
- Coverage depends on when each product was added, and complaints referred to other regulators are
  not in the data.

## Sources (all public domain)

| Source | Shape | How it arrives |
|---|---|---|
| Bulk complaints file (`complaints.csv.zip`, ~377 MB zipped, 15 columns) | Structured | Daily download, skipped if `Last-Modified` is unchanged |
| Past copies of the bulk file (Internet Archive, 49 copies 2020–2026) | Structured | Backfill on request, dated by the CFPB's release date |
| Complaint search API (no key) | Semi-structured JSON | Daily pull of a rolling window of recent complaints |
| CFPB enforcement actions (pages and PDF orders) | Unstructured | The pages read weekly into nested records (done); the PDF orders next |

The CFPB removed narratives, "consumer disputed" and consent fields in 2026, and there is no
per-record "last updated" field, so changes are found by comparing snapshots.

## Pipeline

| Stage | What happens | Tool (licence) |
|---|---|---|
| Ingest | Bulk file and archive copies; API JSON, incremental and cross-checked (done) | httpx; **dlt** (Apache 2.0) |
| Lake (bronze) | Every file kept as published, all text, with checksums; an Iceberg table, one commit per release (done) | Parquet; **Apache Iceberg** via PyIceberg (Apache 2.0) |
| Clean (silver) | Types, product taxonomy across four eras, one row per complaint per snapshot (done) | **dbt-core** + dbt-duckdb, **DuckDB** (MIT) |
| Warehouse (gold) | Star schema, type 2 complaint history, change and transition aggregates, enforcement actions (done) | dbt |
| Data quality | dbt tests, reconciliation between layers, source freshness, a data contract with the site, table specs (done) | dbt, JSON Schema, zod |
| Batch engines | Single-machine DuckDB and Polars (done); one PySpark job on Sail (Rust) and Spark in CI (planned) | Polars (MIT), Sail (Apache 2.0) |
| Orchestration | One DAG: ingest → lake → transform → test → publish, scheduled daily (done) | **Airflow** (Apache 2.0) |
| Documents | Enforcement actions as nested records (lists of products, documents and amounts) (done) | DuckDB nested types; a document database was not needed ([D15](decisions.md)) |
| Serving | Small published files on a static site (done) | Cloudflare Workers (free tier) |
| Web | Charts, history and pipeline status (done); in-browser SQL (M5) | TanStack Start, React, Tailwind, DuckDB-WASM |
| CI | Lint, types, tests, end-to-end run on sample data, browser and accessibility tests, secret scan (done) | GitHub Actions, uv, ruff, ty, pytest, Playwright, gitleaks |

## Milestones

- **M1, the thin slice (v0.1, done).** Download → bronze → dbt warehouse with tests → small published
  files → the website with the latest days, fifteen years of trends and the pipeline's own run.
- **M2, history and incremental loads.** Backfilled snapshots and a type 2 history of every
  complaint, with hosted dbt docs (v0.2); a daily API pull with dlt, reconciled against the bulk
  file (v0.3); bronze as an Iceberg table with time travel (v0.4); a first Findings report (v0.5).
  The cold archive for raw files moves to M3.
- **M3, operations.** A scheduled daily run orchestrated by Airflow, deploying from released code
  only; a run log, two service-level objectives and a public status page; postmortems for real
  incidents ([operations](operations.md)) (v0.6); a cold archive of raw files on Google Drive
  (v0.7). A spec for each table the site reads, checked in CI ([table specs](table-specs.md)) (v0.10).
  Next: storing only the changes between copies, so daily copies fit on disk; an engine
  benchmark (DuckDB, Polars, Sail, Spark).
- **M4, unstructured data and NoSQL.** The CFPB's 386 enforcement actions read into nested
  records, with the money ordered and a reviewed match to complaint companies
  ([enforcement actions](enforcement.md)) (v0.11). Next: "complaints before enforcement" on the
  site and in the findings report; fields from the PDF orders.
- **M5, exploration.** In-browser SQL, a marimo story notebook, infrastructure as code (OpenTofu) for
  the Cloudflare side, downloads in open formats.
- **M6, modelling.** Which complaints get an untimely response (a rare outcome: imbalance, leakage
  checks, calibration), daily volume forecasting against a naive baseline, and record linkage of
  company names with Splink.
- **Later.** A semantic layer (dbt MetricFlow) and dashboards (Apache Superset) on the same metrics;
  lineage with OpenLineage; replaying daily changes as events through Kafka.

## Features planned for the site

- **History the CFPB doesn't keep:** how complaints change after publication, and an "as of" view.
- **Early-warning view:** complaint trends against enforcement actions, backtested, misses shown.
- **Fair comparisons:** complaints per dollar of deposits (FDIC and NCUA data), peer groups.
- **An annotated timeline:** rules, enforcement actions and the CFPB's own changes to the dataset.
- **Pipeline control room and status page:** what ran, what passed, how fresh the data is.
- Tone: neutral and factual. Complaints are not proof of wrongdoing; no "worst company" rankings.

## Open-source equivalents

| Common commercial tool | Used here instead (licence) |
|---|---|
| Snowflake / BigQuery / Databricks SQL | DuckDB (MIT) on Parquet and Iceberg |
| Databricks / EMR Spark | Apache Spark (CI) and Sail (Apache 2.0) running the same PySpark code |
| Glue Data Catalog / Unity Catalog | Iceberg catalog via PyIceberg; a REST catalog (Lakekeeper) is the upgrade path |
| Fivetran / Airbyte Cloud | dlt (Apache 2.0) |
| MongoDB Atlas | Not needed: nested records in DuckDB ([D15](decisions.md)) |
| Looker / Power BI semantic model | dbt MetricFlow (Apache 2.0) |
| Tableau / Power BI | Apache Superset (Apache 2.0), and the public site itself |
| SageMaker / Databricks ML | scikit-learn, LightGBM, MLflow (BSD / MIT / Apache 2.0) |
| Hosted LLM APIs | A local open-weights model with an OSI licence |
| Terraform Cloud | OpenTofu (MPL 2.0) |

GitHub (code, issues, CI) and Cloudflare's free tier (hosting) are the two services used that are
not open source.

## Out of scope

- **Kubernetes:** the whole platform runs on one machine; a cluster would add operations without
  adding capability at this size.
- **R:** Python already covers the analysis, and one language keeps the project easy to follow.
- **n8n and other workflow tools:** Airflow is the orchestrator.
- **DVC:** raw files are versioned by their snapshot date and checksum, and Iceberg keeps table history.
- **Paid cloud services, visitor uploads, and claims about companies beyond what the data shows.**
- **Consumer narratives:** the CFPB withdrew them in 2026. Older copies of the file contain them, so
  bronze drops those columns on load; they are never stored or published.

## Risks

- **The source may shrink or stop.** The database has faced funding cuts and legal challenges.
  Freshness tests flag a stale source, the site shows when it was last updated, and Grumble's own
  snapshots become the record.
- **Upstream changes.** The CFPB changed the dataset several times in 2026. Missing columns fail the
  load; new ones are reported.
- **Disk space.** Each weekly copy of the bulk file is about 377 MB. Raw files stay out of git, and
  older ones move to a cold archive on Google Drive.
- **Reading enforcement actions.** Amounts are read from page text by rules, so an unusual
  phrasing can be misread. Each amount keeps its sentence, a plausibility test flags outsized
  figures, and fixes go in a reviewed corrections table. Company matches are reviewed by a person.
