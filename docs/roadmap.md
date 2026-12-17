# Roadmap

Grumble ingests every public CFPB consumer complaint (about 19.7 million rows, updated daily), keeps
the history the CFPB doesn't, models it into a tested warehouse and publishes a fast, free website.
The question it works toward: **do complaints about a company rise before the CFPB takes action?**

The project covers the whole range of data work on one dataset, from the pipeline to the dashboard,
the analysis, the models and the AI on top. This page shows what Grumble covers in each area of data
work today, the ideas planned for each, and the milestones they ship in. Every idea is a
[GitHub issue](https://github.com/mprathirao-stack/grumble-data-platform/issues) with a "done when"
line, labelled by its area.
The [progress board](https://github.com/users/mprathirao-stack/projects/1) shows every issue as
Next, Later or Done. Decisions and their reasons are in the [decision log](decisions.md).

## The question and its limits

- Complaints are not a statistical sample (the CFPB says so). Companies are compared only after
  normalising (share of a company's own history, or per dollar of deposits), never by raw counts.
- Any "rise before enforcement" finding is a correlation, and the site says so next to it.
- Coverage depends on when each product was added, and complaints referred to other regulators are
  not in the data.
- The tone is neutral, as in a news report: a complaint is one person's account, what the CFPB found or
  alleged is attributed to it, and companies are never ranked by conduct ([D63](decisions.md)).

## Sources (all public domain)

| Source | Shape | How it arrives |
|---|---|---|
| Bulk complaints file (`complaints.csv.zip`, ~377 MB zipped, 15 columns) | Structured | Weekly full copy, skipped if `Last-Modified` is unchanged (done) |
| Past copies of the bulk file (Internet Archive, 49 copies 2020–2026) | Structured | Backfill on request, dated by the CFPB's release date (done) |
| Complaint search API (no key) | Semi-structured JSON | Daily pull of the last 30 days, cross-checked against the file (done) |
| CFPB enforcement actions (pages and PDF orders) | Unstructured | The pages read weekly into nested records (done); the PDF orders in M7 |
| FDIC bank financials and Census population | Structured | Quarterly and yearly downloads, for fair comparisons (M4) |

The CFPB removed narratives, "consumer disputed" and consent fields in 2026, and there is no
per-record "last updated" field, so changes are found by comparing snapshots.

## What Grumble covers in each area

| Area | Shows today | Planned |
|---|---|---|
| Data engineering | Three sources, incremental loads, a versioned Iceberg lake, a dbt warehouse, a daily Airflow run, safe reruns | Spark, S3-style storage, change-only storage |
| Analytics engineering | A star schema, 77 data tests, a type 2 history, table specs, published dbt docs, a semantic layer | |
| Data analysis | Six findings with caveats, a reconciliation of two sources | Complaints before enforcement, statistics, fair comparisons |
| BI | A public site with charts and a status page | Company pages, a BI dashboard, downloads, in-browser SQL |
| Data science | An early-warning backtest, a daily volume forecast, a late-response model, company-name linking, company groups | |
| ML engineering | Experiment tracking in MLflow, a model registry, a model card, daily scoring with retraining, calibration and drift checks | |
| AI engineering | Not yet | Language-model extraction with an evaluation, semantic search, cited answers, incident drafts, themes, plain-English questions |
| Data governance | Contracts, specs, reviewed corrections and matches, freshness, reconciliation and volume tests | Lineage, a metadata catalog |
| Platform | Runs from releases only, dev and production data, objectives, a status page, postmortems, an archive and a restore drill, cost per run, the hosting as code, a home page notice after a failed or late run | |
| Streaming | Not yet | Daily changes replayed as events through Kafka |
| Product and program | One-pager, roadmap, decision log, milestones and issues, release notes, results against each milestone's goal | Nothing open |

### Data engineering

Shows today:

- Batch ingestion from a bulk file, an API (dlt, incremental with a high-water mark) and web pages.
- A lake that keeps every file as published, as an Iceberg table with time travel.
- Reconciliation between sources.
- A daily Airflow run.
- Architecture and data-model diagrams in the [guide](guide.md).
- Safe reruns: a test runs the same day twice and gets the same warehouse and site data.

Ideas:

- The complaint history as a PySpark job, on Sail and on Spark in CI, identical to dbt's table
  (done; [engine benchmark](engine-benchmark.md#the-history-as-a-pyspark-job),
  [#65](https://github.com/mprathirao-stack/grumble-data-platform/issues/65)).
- The lake on S3 storage (SeaweedFS) behind an Iceberg REST catalog (Lakekeeper), as local
  processes; the dev lake builds the same tables as from files (done; [lakehouse](lakehouse.md),
  [#66](https://github.com/mprathirao-stack/grumble-data-platform/issues/66)).
- Storing only the changes between copies so daily copies fit on disk: a daily copy adds about
  0.3 MB instead of 175 MB, every change file checked by rebuilding the copy, and the warehouse at
  four copies is 1.5 GB instead of 4.9 GB (done; [operations](operations.md),
  [#32](https://github.com/mprathirao-stack/grumble-data-platform/issues/32)).
- An engine benchmark: the same four queries on DuckDB, Polars and Sail on 19 million complaints,
  and on Spark in CI; every engine gives the same answers (done; [engine benchmark](engine-benchmark.md),
  [#33](https://github.com/mprathirao-stack/grumble-data-platform/issues/33)).

### Analytics engineering

Shows today:

- A star schema with conformed company, product and date dimensions.
- Product names mapped across four taxonomy eras.
- 77 data tests.
- A type 2 history.
- A spec for every table the site reads.
- Column definitions written once and published as dbt docs.
- Complaints, the timely-response rate and the credit-bureau share defined once with dbt MetricFlow;
  the site's headline numbers and monthly chart are computed from those definitions
  (done; [semantic layer](semantic-layer.md),
  [#57](https://github.com/mprathirao-stack/grumble-data-platform/issues/57)).

Ideas:

### Data analysis

Shows today:

- A findings report with seven findings, each number computed from the warehouse and each caveat
  stated.
- Late-arriving data shaded rather than hidden.
- States per 100,000 people on a tile map, and the largest banks per $1 billion of deposits, from
  two more public sources (done; [fair comparisons](fair-comparisons.md),
  [#55](https://github.com/mprathirao-stack/grumble-data-platform/issues/55)).
- Every comparison in the report with an effect size, a 95% interval and its method named
  (done; [D24](decisions.md), [#54](https://github.com/mprathirao-stack/grumble-data-platform/issues/54)).

Ideas:

- Complaints before enforcement, as an event study against peer companies with a confidence interval
  and the misses shown (done; [results](before-enforcement.md), [#36](https://github.com/mprathirao-stack/grumble-data-platform/issues/36)).

### BI

Shows today:

- A public site with the latest days, fifteen years of trends, how complaints change after
  publication, and a status page.
- Every chart has a table view.
- A page per company with its complaints, share, timely responses and enforcement actions on one
  timeline (done; [company pages](company-pages.md),
  [#53](https://github.com/mprathirao-stack/grumble-data-platform/issues/53)).
- Every published table as Parquet and CSV, with its description, grain, freshness, columns and
  row count ([downloads](https://grumble.mprathi.com/tables),
  [#38](https://github.com/mprathirao-stack/grumble-data-platform/issues/38)).
- SQL on those tables in the browser with DuckDB, with no server: examples, the result as CSV
  ([query page](https://grumble.mprathi.com/sql),
  [#37](https://github.com/mprathirao-stack/grumble-data-platform/issues/37)).
- A dashboard on the semantic layer, filtered by year, product, state and company, with the filters
  in the address so a view can be shared ([dashboard](https://grumble.mprathi.com/dashboard),
  [#58](https://github.com/mprathirao-stack/grumble-data-platform/issues/58)).

### Data science

Shows today:

- An early-warning signal backtested against past enforcement actions, with its hit rate, lead
  time, precision against the base rate and misses. It does not work, at any of three thresholds
  (done; [results](early-warning.md),
  [#56](https://github.com/mprathirao-stack/grumble-data-platform/issues/56)).
- A daily volume forecast, chosen on one half-year and tested on the next against repeating last
  week. It ties the baseline overall and beats it a few days ahead (done;
  [forecast](forecast.md), [#41](https://github.com/mprathirao-stack/grumble-data-platform/issues/41)).
- A late-response model using only what is known when a complaint is sent, tested on later months
  than it was built on. It beats the company's recent late rate (average precision 0.82 against
  0.74) (done; [late responses](late-response.md),
  [#40](https://github.com/mprathirao-stack/grumble-data-platform/issues/40)).
- Company names linked with Splink and a match probability, scored on 185 pairs checked by an AI assistant:
  14 of 14 links right, 14 of 18 duplicates found, cross-validated. The CFPB's list has few
  duplicates: 19 pairs among 8,265 names (done; [linking company names](company-links.md),
  [#42](https://github.com/mprathirao-stack/grumble-data-platform/issues/42)).
- Companies grouped by their product, issue and response mix into five stable groups, named and
  shown with examples. Collection agencies split by how they close complaints, and the credit
  bureaus split too (done; [companies grouped by their complaints](segments.md),
  [#61](https://github.com/mprathirao-stack/grumble-data-platform/issues/61)).

### ML engineering

- Every training run logged to MLflow with its data version, code, settings and scores; each
  late-response run registers a model version, described by a model card (done;
  [model card](model-card.md), [#59](https://github.com/mprathirao-stack/grumble-data-platform/issues/59)).
- New complaints scored in the daily run with the newest registered model, retrained when newer
  outcomes are final, calibrated, and checked for drift (done;
  [scoring every day](late-response.md#scoring-every-day),
  [#60](https://github.com/mprathirao-stack/grumble-data-platform/issues/60)).

### AI engineering

Ideas:

- A local open model reading the enforcement orders into validated fields, checked by a second
  model and scored against a model-made answer key, with each prompt version kept with its score
  ([results](order-reading.md), [#62](https://github.com/mprathirao-stack/grumble-data-platform/issues/62)).
- Search the orders by meaning: paragraph embeddings stored in DuckDB, combined with keyword
  search, scored on 30 test searches (done; [results](order-search.md), [#75](https://github.com/mprathirao-stack/grumble-data-platform/issues/75)).
- Questions about the orders answered from the paragraphs the search returns, with citations,
  scored on whether answers are supported and on saying "not in the orders" when they aren't
  (done; [results](order-answers.md), [#76](https://github.com/mprathirao-stack/grumble-data-platform/issues/76)).
- A draft incident summary when a run fails, from an agent with read-only tools, shown on the
  status page; the right cause in 10 of 10 tuning cases and 4 of 4 held-out faults (done;
  [incident drafts](incidents.md), [#77](https://github.com/mprathirao-stack/grumble-data-platform/issues/77)).
- A written summary on each company page by a local model, every number checked against the
  page's facts before it is kept and again when the site is built; 170 of 172 passed in the first
  run (done; [company pages](company-pages.md#the-written-summary),
  [#78](https://github.com/mprathirao-stack/grumble-data-platform/issues/78)).
- A small model fine-tuned with LoRA on 100 orders labelled by the open models, scored on the
  same 30 orders as the large model: valid records went from 4 of 30 to 28 of 30 and laws F1 from
  0.21 to 0.84, against 0.98 for the large model (done; [fine-tuning](order-finetune.md),
  [#79](https://github.com/mprathirao-stack/grumble-data-platform/issues/79)).
- Themes in the enforcement actions: each action matched by sentence embeddings to a codebook of
  conduct, since unguided clusters followed writing style; 39 of 60 held-out actions read right,
  and payments and account errors became the main theme (done; [themes](themes.md),
  [#63](https://github.com/mprathirao-stack/grumble-data-platform/issues/63)).
- Plain-English questions answered through the semantic layer: a local model fills in a query
  form, never SQL, and the code drops filters the question doesn't name; 41 or 42 of 45
  development questions and 5 to 7 of 9 held-out ones right over three runs (done;
  [Ask Grumble](ask.md), [#64](https://github.com/mprathirao-stack/grumble-data-platform/issues/64)).

### Data governance

Shows today:

- A data contract between pipeline and site.
- Table specs with owners and breaking-change rules.
- Freshness and reconciliation tests.
- A volume check: a new copy of the bulk file with more than 1% fewer complaints than the last is
  refused before it is loaded.
- Reviewed corrections and company matches, each with a reason.
- Consumer narratives dropped on load.
- Lineage from dbt and Airflow as OpenLineage events, with tables, owners, specs and column
  lineage shown in OpenMetadata (in CI; [lineage](lineage.md),
  [#67](https://github.com/mprathirao-stack/grumble-data-platform/issues/67)).

### Platform

Shows today:

- Runs only from released code.
- Two service-level objectives on a public status page.
- Separate dev and production data, with a safe copy from production into dev.
- Time and disk use per run on the status page, and a measured speed-up of the build.
- The hosting as code, with a drill that recreates it.
- Postmortems.
- A cold archive on Google Drive with least-privilege access, and a restore drill that proves a
  copy comes back intact.
- Free hosting.
- A notice on the home page after a failed or late run
  ([#155](https://github.com/mprathirao-stack/grumble-data-platform/issues/155)), in place of a direct alert (D59).

### Streaming

Shows today:

- Each copy's changes replayed as Kafka events (Redpanda), with a streaming count per company that
  matches the batch one for every copy: 22.1 million events on the dev lake, 0 differences (done;
  [streaming](streaming.md), [#68](https://github.com/mprathirao-stack/grumble-data-platform/issues/68)).

### Product and program

Shows today:

- A [one-pager](one-pager.md) with users, metrics and scope.
- This roadmap.
- A [decision log](decisions.md) with the alternatives considered.
- Milestones and issues on GitHub.
- Release notes for every change.
- An [operations guide](operations.md) and postmortems.
- [Results](milestone-results.md) for each finished milestone: what was planned, what shipped, the
  numbers, and what slipped and why.

## Milestones

Sizes are rough estimates in working days.

- **M1, the thin slice (v0.1, done; [results](milestone-results.md#m1-the-thin-slice-9-december-2026)).** Download → bronze → dbt warehouse with tests → small
  published files → the website with the latest days, fifteen years of trends and the pipeline's own
  run.
- **M2, history and incremental loads (v0.2 to v0.5, done; [results](milestone-results.md#m2-history-and-incremental-loads-10-december-2026)).** Backfilled snapshots and a type 2
  history with hosted dbt docs; a daily API pull with dlt, reconciled against the bulk file; bronze
  as an Iceberg table with time travel; a first findings report.
- **M3, operations (v0.6 to v0.17, done; [results](milestone-results.md#m3-operations-10-to-14-december-2026)).**
  A daily Airflow run from released code, objectives and a status page, postmortems, a cold
  archive, table specs, a row-count check, a rerun test, dev and production data, a restore drill,
  headline numbers from each day's file, cost per run, the hosting as code. A home page notice later took the place of alerts.
- **M7, first slice: reading and searching the orders (v0.18 to v0.21, done).** Reading the orders
  with a language model and its evaluation, search by meaning, and cited answers (#62, #75, #76).
  The incident draft (#77) came later and goes on the status page, since there is no direct alert (#47).
- **M4, enforcement and analysis (v0.11, v0.19 and v0.22 to v0.25, done; [results](milestone-results.md#m4-enforcement-and-analysis-14-december-2026)).**
  The 386 enforcement actions read into records and matched to complaint companies
  ([enforcement actions](enforcement.md)); complaints before enforcement, company pages,
  statistics in the report, fair comparisons, an early-warning backtest.
- **M5, BI and self-serve (v0.26 to v0.30, done; [results](milestone-results.md#m5-bi-and-self-serve-14-to-15-december-2026)).**
  A semantic layer, a dashboard on it, downloads, in-browser SQL.
- **M6, data science and ML (v0.31 to v0.36, done; [results](milestone-results.md#m6-data-science-and-ml-15-december-2026)).**
  The late-response classifier with tracking, a model card and daily scoring; a forecast;
  segmentation; probabilistic name matching.
- **M7, AI, the rest (next, about 5 days).** Incident drafts, company summaries, themes, plain-English
  questions and the optional fine-tuning comparison, each with an evaluation.
- **M8, platform at scale (about 9 days).** Spark, S3-style storage and a catalog service, lineage
  and a metadata catalog, Kafka, change-only storage, a benchmark.
- **M9, product desk (started).** The product work around the AI. The
  [AI quality page](https://grumble.mprathi.com/quality) shows every AI feature's scores and misses
  (done, [#127](https://github.com/mprathirao-stack/grumble-data-platform/issues/127)). The
  [weekly review](https://grumble.mprathi.com/reviews) is written from Grumble's own numbers and checked
  by code before it is published (done, [weekly review](weekly-review.md),
  [#128](https://github.com/mprathirao-stack/grumble-data-platform/issues/128)). Drafts that would lead to an action wait
  on a private [approval desk](approval-desk.md) for a person's decision (done,
  [#129](https://github.com/mprathirao-stack/grumble-data-platform/issues/129)). A private [morning
  brief](morning-brief.md) lists what needs attention after each run (done,
  [#130](https://github.com/mprathirao-stack/grumble-data-platform/issues/130)). A model drafts a feature's
  [product requirements](prd-partner.md) and a person accepts or rewrites each section (built,
  [#131](https://github.com/mprathirao-stack/grumble-data-platform/issues/131)). AI reviewers
  try the live site, and their findings are [grouped into draft issues](feedback.md) together with
  readers' answers to "Was this page useful?" (built, [#132](https://github.com/mprathirao-stack/grumble-data-platform/issues/132)).
  A [coding agent](coding-agent.md) proposes a change for an
  issue, which a person approves before any test runs or branch exists (built,
  [#133](https://github.com/mprathirao-stack/grumble-data-platform/issues/133)).

The order follows what each step adds: first the operations gaps a reviewer would notice, then a
first AI slice on the enforcement orders, because the orders are the richest text Grumble holds and
the later AI work builds on reading them, then the project's own question, then BI, models and the
rest of the AI work, and the scale-out work last because the one-machine
platform already answers every question here.

## Pipeline

| Stage | What happens | Tool (licence) |
|---|---|---|
| Ingest | Bulk file and archive copies; API JSON, incremental and cross-checked (done) | httpx; **dlt** (Apache 2.0) |
| Lake (bronze) | Every file kept as published, all text, with checksums; an Iceberg table, one commit per release (done) | Parquet; **Apache Iceberg** via PyIceberg (Apache 2.0) |
| Clean (silver) | Types, product taxonomy across four eras, one row per complaint per snapshot (done) | **dbt-core** + dbt-duckdb, **DuckDB** (MIT) |
| Warehouse (gold) | Star schema, type 2 complaint history, change and transition aggregates, enforcement actions (done) | dbt |
| Data quality | dbt tests, reconciliation between layers, source freshness, a data contract with the site, table specs (done) | dbt, JSON Schema, zod |
| Batch engines | Single-machine DuckDB and Polars (done); the benchmark's PySpark queries and the complaint history as a PySpark job, on Sail (Rust) locally and on Spark in CI (done) | Polars (MIT), Sail (Apache 2.0) |
| Orchestration | One DAG: ingest → lake → transform → test → publish, scheduled daily (done) | **Airflow** (Apache 2.0) |
| Documents | Enforcement actions as nested records (lists of products, documents and amounts) (done) | DuckDB nested types; a document database was not needed ([D15](decisions.md)) |
| Serving | Small published files on a static site (done) | Cloudflare Workers (free tier) |
| Web | Charts, history and pipeline status (done); in-browser SQL (M5) | TanStack Start, React, Tailwind, DuckDB-WASM |
| CI | Lint, types, tests, end-to-end run on sample data, browser and accessibility tests, secret scan (done) | GitHub Actions, uv, ruff, ty, pytest, Playwright, gitleaks |

## Open-source equivalents

| Common commercial tool | Used here instead (licence) |
|---|---|
| Snowflake / BigQuery / Databricks SQL | DuckDB (MIT) on Parquet and Iceberg |
| Databricks / EMR Spark | Apache Spark (CI) and Sail (Apache 2.0) running the same PySpark code (M8) |
| Glue Data Catalog / Unity Catalog | Iceberg catalog via PyIceberg; a Lakekeeper REST catalog for the dev lake ([lakehouse](lakehouse.md)) |
| Amazon S3 | Local disk; the dev lake on SeaweedFS (Apache 2.0) through the S3 API ([lakehouse](lakehouse.md)) |
| Fivetran / Airbyte Cloud | dlt (Apache 2.0) |
| MongoDB Atlas | Not needed: nested records in DuckDB ([D15](decisions.md)) |
| Looker / Power BI semantic model | dbt MetricFlow (Apache 2.0) (M5) |
| Tableau / Power BI | The site's dashboard on the semantic layer (M5), and the public site itself |
| Collibra / Alation | OpenMetadata (Apache 2.0) with OpenLineage, in CI ([lineage](lineage.md)) |
| SageMaker / Databricks ML | scikit-learn, LightGBM, MLflow (BSD / MIT / Apache 2.0) (M6) |
| Hosted LLM APIs | A local open-weights model with an OSI licence (M7) |
| Pinecone / hosted vector databases | DuckDB's `vss` extension (MIT) (M7) |
| Confluent Cloud | Redpanda, through the Kafka protocol ([streaming](streaming.md)) |
| Terraform Cloud | cf's typed config file, with a recreate drill (M3); OpenTofu (MPL 2.0) if resources outgrow it |

GitHub (code, issues, CI) and Cloudflare's free tier (hosting) are the two services used that are
not open source.

## Out of scope

- **Kubernetes:** the whole platform runs on one machine; a cluster would add operations without
  adding capability at this size.
- **R:** Python already covers the analysis, and one language keeps the project easy to follow.
- **n8n and other workflow tools:** Airflow is the orchestrator.
- **DVC:** raw files are versioned by their snapshot date and checksum, and Iceberg keeps table
  history.
- **Paid cloud services, visitor uploads, and claims about companies beyond what the data shows.**
- **Consumer narratives:** the CFPB withdrew them in 2026. Older copies of the file contain them, so
  bronze drops those columns on load; they are never stored or published.

## Risks

- **The source may shrink or stop.** The CFPB could change the file or stop publishing it.
  Freshness tests flag a stale source, the site shows when it was last updated, and Grumble's own
  snapshots become the record.
- **Upstream changes.** The CFPB changed the dataset several times in 2026. Missing columns fail the
  load; new ones are reported.
- **Disk space.** Each copy of the bulk file is a zip of up to 1.6 GB; the lake keeps only its
  changes (about 0.3 MB a day). Raw files stay out of git, and older ones move to a cold archive on
  Google Drive.
- **Reading enforcement actions.** Amounts are read from page text by rules, so an unusual phrasing
  can be misread. Each amount keeps its sentence, a plausibility test flags outsized figures, and
  fixes go in a reviewed corrections table. Company matches are reviewed by a person.
