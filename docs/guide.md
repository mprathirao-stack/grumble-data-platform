# Guide to Grumble

This page links every part of Grumble in one place. It explains how the pieces work together and
where each data concept appears in the project, for both built and planned work. It is written for
anyone learning these concepts who wants a real example of each one, or who wants to see how one
part of the project works. If data work is new to you, read
[Grumble explained from scratch](from-scratch.md) first.

How to read it: start with [Every page](#every-page) to know where things are, then
[How it fits together](#how-it-fits-together) for the whole picture, then look up any concept in
[Data concepts, one by one](#data-concepts-one-by-one). Each concept says what it means in plain
words, where to see it in Grumble, and whether it is built or planned (with the issue that tracks it).

## Every page

### The live site

| Page | What it shows |
|---|---|
| [Home](https://grumble.mprathi.com) | What Grumble does in four steps, the headline numbers and the sections listed below |
| [Latest days](https://grumble.mprathi.com/#latest) | Complaints received per day, recent days shaded because they are still arriving |
| [Trends](https://grumble.mprathi.com/#history) | Complaints per month since 2011, by product family |
| [Enforcement](https://grumble.mprathi.com/#enforcement) | Whether complaints rise before an enforcement action, against peer companies |
| [Changes](https://grumble.mprathi.com/#changes) | How complaints change after they are published (from the history table) |
| [Daily pull](https://grumble.mprathi.com/#feed) | The daily API pull compared with the bulk file |
| [Pipeline](https://grumble.mprathi.com/#pipeline) | How today's numbers were made: models built, tests passed, timings |
| [From raw to finished](https://grumble.mprathi.com/journey) | Real complaints followed from the CFPB's file to the site's numbers, with every change made on the way, then the three harder steps: rebuilding history, matching company names and reading amounts out of legal text |
| [Weekly review](https://grumble.mprathi.com/reviews) | What happened each week, written by an AI model from facts worked out by code, with the sources of every sentence |
| [AI quality](https://grumble.mprathi.com/quality) | Test scores for every job the AI does, all runs included, with examples of what it got wrong |
| [Approval desk](https://grumble.mprathi.com/desk) | How AI helps run the project and a person checks its drafts: a real example, the counts so far, and made-up drafts to try |
| [Status](https://grumble.mprathi.com/status) | The daily run, its two objectives and every recent run, failures included |
| [Findings report](https://grumble.mprathi.com/findings) | Eight findings, every number computed from the warehouse, with caveats |
| [Warehouse docs (dbt)](https://grumble.mprathi.com/data/dbt/) | Every table and column, its tests, its SQL and the lineage graph |
| [site.json](https://grumble.mprathi.com/data/site.json), [status.json](https://grumble.mprathi.com/data/status.json) | The raw files the site reads, checked against [the contract](../contracts/) |
| [Health check](https://grumble.mprathi.com/health) | A machine-readable "is the site up" answer |

### Progress on GitHub

| Page | What it shows |
|---|---|
| [Progress board](https://github.com/users/mprathirao-stack/projects/1) | Every issue as Next, Later or Done. Filter by area with `label:"area: data science"` |
| [Milestones](https://github.com/mprathirao-stack/grumble-data-platform/milestones) | M1 to M8, with how many issues are done and open in each |
| [Issues](https://github.com/mprathirao-stack/grumble-data-platform/issues) | Each piece of work with a "done when" line |
| [Releases](https://github.com/mprathirao-stack/grumble-data-platform/releases) | Every change in order, with notes and test counts |
| [Pull requests](https://github.com/mprathirao-stack/grumble-data-platform/pulls?q=is%3Apr) | The detail behind each release |
| [CI runs](https://github.com/mprathirao-stack/grumble-data-platform/actions) | Lint, types, tests and the end-to-end run for every change |

### The documents

| Document | What it answers |
|---|---|
| [README](../README.md) | What Grumble is, the results, how to run it |
| [Explained from scratch](from-scratch.md) | The whole project for someone new to data: each step, tool and concept, with links to learn more |
| [One-pager](one-pager.md) | The problem, the users, success metrics and scope |
| [About the data](about-the-data.md) | What the CFPB database contains, every field, what it leaves out, and how to read it fairly |
| [Roadmap](roadmap.md) | What Grumble covers in each area of data work, the plans for each, milestones M1 to M8 |
| [Decision log](decisions.md) | Sixty-three decisions, each with the alternatives and the reason |
| [Operations](operations.md) | The daily run, its objectives, settings, and what to do when it fails |
| [Postmortems](postmortems/) | What went wrong, why, and what changed afterwards |
| [Table specs](table-specs.md) | What each table the site reads promises, and what counts as a breaking change |
| [Enforcement actions](enforcement.md) | How enforcement pages are read and matched to complaint companies |
| [Complaints before enforcement](before-enforcement.md) | The event study: method, result, what is left out |
| [Reading the orders](order-reading.md) | The local model that reads the orders, and its evaluation |
| [Searching the orders](order-search.md) | Keyword, meaning and combined search, and their scores |
| [Asking the orders](order-answers.md) | Cited answers from a local model, and their scores |
| [Fine-tuning a small model](order-finetune.md) | A small model trained with LoRA to read the orders, against prompting it and the large model |
| [Streaming](streaming.md) | Each copy's changes replayed as Kafka events, and a streaming count that matches the batch one |
| [Lineage](lineage.md) | Lineage from dbt and Airflow as OpenLineage events, shown in OpenMetadata with owners and specs |
| [Company pages](company-pages.md) | One page per company: complaints, share, timely responses and actions |
| [What people complain about](complaint-patterns.md) | The most common kinds of complaint, each with its trend and an example |
| [Fair comparisons](fair-comparisons.md) | States per 100,000 people and banks per $1 billion of deposits |
| [Early warning](early-warning.md) | A complaint signal backtested against enforcement actions, and why it fails |
| [Semantic layer](semantic-layer.md) | The metrics defined once with dbt MetricFlow, and how the site reads them |
| [Forecast](forecast.md) | The daily complaint forecast, how it was tested and how it compares with last week's numbers |
| [Late responses](late-response.md) | The model that predicts which complaints get a late answer, how it was tested and its limits |
| [Linking company names](company-links.md) | Which complaint company names are the same company, with Splink, and how well it does on checked pairs |
| [Ask Grumble](ask.md) | Plain-English questions answered through the semantic layer, how they are checked, and the score |
| [Themes in the enforcement actions](themes.md) | Each action's kind of conduct, how well that was checked, and how the themes changed over time |
| [Companies grouped by their complaints](segments.md) | Five groups of companies by product, issue and response mix, how they were chosen, and what stands out |
| [Model card](model-card.md) | The late-response model on one page: its use, data, scores against the baseline, limits, and how runs are tracked |
| [Column definitions](../transform/models/columns.md) | Each column defined once, reused by the dbt docs |
| This guide | Where everything is and how each concept appears |

## How it fits together

Data moves left to right. Each box names the step and the file that does it.

```mermaid
flowchart LR
  subgraph Sources
    A[Bulk file<br/>complaints.csv.zip]
    B[Complaint search API]
    C[Enforcement action pages]
    D[Internet Archive<br/>past copies]
  end
  subgraph Lake["Lake (bronze)"]
    E[Raw files + manifests<br/>ingest/bulk.py]
    F[Iceberg table<br/>bronze.complaints<br/>lake.py]
    G[API rows<br/>ingest/api.py, dlt]
    H[Nested action records<br/>ingest/enforcement.py]
  end
  subgraph Warehouse["Warehouse (dbt + DuckDB)"]
    I[Silver: staging models<br/>typed, cleaned]
    J[Gold: star schema,<br/>history, aggregates]
    K[77 data tests]
  end
  subgraph Out["Published"]
    L[site.json + Parquet<br/>publish.py]
    M[Findings report<br/>notebooks/findings.py]
    N[dbt docs]
    O[Website<br/>Cloudflare Workers]
  end
  A --> E --> F --> I
  D --> E
  B --> G --> I
  C --> H --> I
  I --> J --> K --> L --> O
  J --> M --> O
  J --> N --> O
  P[Airflow, daily 11:30 UTC<br/>orchestration/dags/grumble_daily.py] -.runs every step.-> E
  P -.-> L
  P -.writes.-> Q[status.json] --> O
```

The order of one daily run, from the [DAG](../orchestration/dags/grumble_daily.py): `preflight`
(enough disk, settings present) → `fetch` → `bronze` → `api` → `check` (API against the file) →
`enforcement` (weekly) → `build` (dbt models and tests) → `publish` → `report` → `promote` (swap the
new data in whole) → `status` and `deploy`, plus `drive` (archive) and `prune` (free disk). If any step
before `promote` fails, the site keeps yesterday's data and the status page shows the failure.

### The warehouse's tables and how they join

```mermaid
erDiagram
  fct_complaints }o--|| dim_company : company_key
  fct_complaints }o--|| dim_product : product_key
  fct_complaints }o--|| dim_date : date_received
  fct_complaints ||--o{ dim_complaint_history : complaint_id
  bridge_enforcement_companies }o--|| dim_company : company_key
  bridge_enforcement_companies }o--|| fct_enforcement_actions : action_id
  fct_complaints {
    varchar complaint_id PK
    date date_received
    varchar company_key FK
    varchar product_key FK
    varchar issue
    varchar state
    boolean is_timely
  }
  dim_company {
    varchar company_key PK
    varchar company_name
    bigint complaints_all_time
  }
  dim_product {
    varchar product_key PK
    varchar product_family
    varchar taxonomy_era
  }
  dim_date {
    date date_day PK
    date month_start
  }
  dim_complaint_history {
    varchar complaint_id
    date valid_from
    date valid_to
    boolean is_removed
  }
  fct_enforcement_actions {
    varchar action_id PK
    date filed_on
    bigint civil_penalty_usd
    bigint redress_usd
  }
  bridge_enforcement_companies {
    varchar action_id FK
    varchar company_key FK
    varchar match_method
  }
```

Only the main columns are shown; the [warehouse docs](https://grumble.mprathi.com/data/dbt/) list
them all. The aggregates (`agg_monthly_by_family`, `agg_snapshot_changes`,
`agg_response_transitions`, `agg_api_reconciliation`, `agg_arrivals_by_hour`) are built from these
tables for the site and the report.

## Data concepts, one by one

**Built** means it runs today, with the release that added it. **Planned** links the issue that
tracks it. The area column names the kind of data work the concept belongs to;
the [roadmap](roadmap.md#what-grumble-covers-in-each-area) has the same view by area.

### Getting data in

| Concept | In plain words | Where to see it in Grumble | Status | Area |
|---|---|---|---|---|
| Batch ingestion | Copying a whole dataset on a schedule | `fetch` downloads the bulk file ([ingest/bulk.py](../src/grumble/ingest/bulk.py)) | Built, v0.1 | Data engineering |
| Change detection | Skipping work when nothing changed | `fetch` asks the server for `Last-Modified` before downloading | Built, v0.1 | Data engineering |
| Incremental loading | Loading only what is new since the last run | The API pull keeps a high-water mark with dlt ([ingest/api.py](../src/grumble/ingest/api.py)) | Built, v0.3 | Data engineering |
| Backfill | Loading past data after the fact | Past copies of the file from the Internet Archive ([ingest/archive.py](../src/grumble/ingest/archive.py)) | Built, v0.2 | Data engineering |
| Web scraping, politely | Reading pages built for people, slowly and with a named client | Enforcement pages, one request every 1.5 seconds ([ingest/enforcement.py](../src/grumble/ingest/enforcement.py)) | Built, v0.11 | Data engineering |
| Structured, semi-structured, unstructured | Tables, JSON, and free text | The CSV, the API's JSON, and enforcement page text | Built | Data engineering |
| Checksums and manifests | A fingerprint of each file, to prove it is unchanged | SHA-256 in each copy's `manifest.json` | Built, v0.1 | Data governance |
| Fair comparisons with outside data | Joining other datasets so big and small can be compared | FDIC deposits and Census population ([fair comparisons](fair-comparisons.md)) | Built, [#55](https://github.com/mprathirao-stack/grumble-data-platform/issues/55) | Data analysis |

### Storing it

| Concept | In plain words | Where to see it in Grumble | Status | Area |
|---|---|---|---|---|
| Data lake | Files kept as they arrived, cheaply, for any later use | `data/bronze/`, one Parquet file per copy, every column as text | Built, v0.1 | Data engineering |
| Medallion layers | Bronze (raw), silver (cleaned), gold (ready to use) | Bronze in the lake, silver = dbt `staging`, gold = dbt `marts` ([D1](decisions.md)) | Built, v0.1 | Data engineering |
| Columnar files (Parquet) | Storing by column, so reading a few columns is fast | Every lake and published file | Built, v0.1 | Data engineering |
| Table format (Iceberg) | Turns a folder of files into a table with commits | `bronze.complaints` ([lake.py](../src/grumble/lake.py), [D9](decisions.md)) | Built, v0.4 | Data engineering, platform |
| Time travel | Reading a table as it was at an earlier commit | `uv run grumble lake`, then build with `lake_snapshot_id` | Built, v0.4 | Data engineering |
| Nested data | A list inside a row (an action's many amounts) | `bronze_enforcement.actions` uses DuckDB lists and structs ([D15](decisions.md)) | Built, v0.11 | Data engineering |
| Cold archive | Old raw files moved to cheaper storage | Google Drive, checked by MD5 ([drive.py](../src/grumble/drive.py), [D10](decisions.md)) | Built, v0.7 | Platform |
| Object storage (S3 API) | The storage cloud lakehouses use | The dev lake on SeaweedFS behind a Lakekeeper REST catalog, identical builds to the file lake ([lakehouse](lakehouse.md)) | Built, v0.45 | Platform |
| Storing only changes | Keeping differences instead of whole copies | Each copy after the first stored as its changes, checked by rebuilding it; `complaints_as_of(day)` rebuilds any copy ([operations](operations.md), [D40](decisions.md)) | Built, [#32](https://github.com/mprathirao-stack/grumble-data-platform/issues/32) | Data engineering |

### Shaping it

| Concept | In plain words | Where to see it in Grumble | Status | Area |
|---|---|---|---|---|
| Transformation as code (dbt) | SQL models that build tables, versioned and tested | [transform/models/](../transform/models/) | Built, v0.1 | Analytics engineering |
| Star schema | One fact table of events, joined to dimension tables that describe them | `fct_complaints` with company, product and date ([diagram](#the-warehouses-tables-and-how-they-join)) | Built, v0.1 | Analytics engineering |
| Seeds and mapping tables | Small reviewed CSVs that fix or map values | Product names across four eras, corrections, company matches ([transform/seeds/](../transform/seeds/)) | Built, v0.1 | Analytics engineering |
| Slowly changing dimension, type 2 | Keeping every version of a record with dates | `dim_complaint_history` with `valid_from` and `valid_to` ([D7](decisions.md)) | Built, v0.2 | Analytics engineering |
| Incremental models | Rebuilding only what changed in a big table | `stg_complaint_versions` added only new copies (v0.2); since #32 the history tables are rebuilt only when the copies or their SQL change ([reuse_history.sql](../transform/macros/reuse_history.sql)) | Built, v0.2 | Analytics engineering |
| Entity resolution | Deciding which names mean the same company | `grumble match`, exact names automatic, close ones reviewed ([match.py](../src/grumble/match.py), [D16](decisions.md)) | Built, v0.11 | Data governance, data science |
| Probabilistic record linkage | Matching by learned scores instead of rules | Splink on company names, scored on pairs checked by an AI assistant ([linking company names](company-links.md)) | Built, [#42](https://github.com/mprathirao-stack/grumble-data-platform/issues/42) | Data science |
| Semantic layer | Each metric defined once, used everywhere | dbt MetricFlow for complaints, timely-response rate, credit-bureau share ([semantic layer](semantic-layer.md)) | Built, [#57](https://github.com/mprathirao-stack/grumble-data-platform/issues/57) | Analytics engineering |
| Distributed compute (Spark) | Splitting work over many machines | The complaint history as a PySpark job, on Sail and on Spark in CI, identical to dbt's ([engine benchmark](engine-benchmark.md#the-history-as-a-pyspark-job)) | Built, v0.44 | Data engineering |
| Engine benchmarking | Measuring which engine is fastest for this work | Four queries on DuckDB, Polars and Sail, timed, and on Spark in CI, checked ([engine benchmark](engine-benchmark.md)) | Built, v0.43 | Platform |

### Trusting it

| Concept | In plain words | Where to see it in Grumble | Status | Area |
|---|---|---|---|---|
| Data tests | Checks on the data itself (no blanks, no duplicates, valid values) | 77 dbt tests, plus [transform/tests/](../transform/tests/) | Built, v0.1 | Analytics engineering |
| Tests gate publishing | A failed check stops bad data from going live | `build` must pass before `publish` ([D3](decisions.md)) | Built, v0.1 | Data governance |
| Data contract | A typed promise between producer and consumer | [contracts/site.schema.json](../contracts/site.schema.json), checked on both sides ([D4](decisions.md)) | Built, v0.1 | Data governance |
| Freshness | Is the data recent enough? | dbt source freshness (v0.1), and the 30-hour objective (v0.6) | Built, v0.1 | Data governance, platform |
| Reconciliation | Do two sources agree? | API against the bulk file (`agg_api_reconciliation`, [D11](decisions.md), [D14](decisions.md)) | Built, v0.3 | Data governance |
| Late-arriving data | Recent numbers that will still grow | Shaded on the site rather than hidden ([D5](decisions.md)) | Built, v0.1 | Data analysis, BI |
| Table specs | Grain, owner, freshness and readers written for each table | [table-specs.md](table-specs.md), enforced by a test | Built, v0.10 | Data governance |
| Plausibility checks and corrections | Catching values that cannot be right and fixing them with a source | Penalties over $3 billion fail a test; fixes go in a reviewed seed | Built, v0.11 | Data governance |
| Privacy by design | Not keeping what you should not | Consumer narratives dropped on load, never stored | Built, v0.2 | Data governance |
| Volume checks | Catching a file with far fewer rows than usual | The bronze step refuses a copy with more than 1% fewer complaints than the last ([bronze.py](../src/grumble/ingest/bronze.py)); a data test warns if one is let through by hand | Built, v0.12.0 | Data governance |
| Idempotency | Running twice gives the same result | A test runs the same day twice on the sample and checks every warehouse table and published file come out the same ([test_end_to_end.py](../tests/test_end_to_end.py)) | Built, v0.12.1 | Data engineering |
| Lineage and a metadata catalog | Where each column came from, and a searchable list of tables | dbt's lineage graph ([warehouse docs](https://grumble.mprathi.com/data/dbt/)); OpenLineage events, shown in OpenMetadata with owners and column lineage ([lineage](lineage.md)) | Built, v0.46 | Data governance |

### Running it

| Concept | In plain words | Where to see it in Grumble | Status | Area |
|---|---|---|---|---|
| Orchestration | Running steps in order, on a schedule, with retries | Airflow DAG ([grumble_daily.py](../orchestration/dags/grumble_daily.py), [D13](decisions.md)) | Built, v0.6 | Data engineering, platform |
| Releases only in production | The scheduled run uses tagged code, never work in progress | The run's checkout moves to each new release | Built, v0.6 | Platform |
| Atomic swap | New data replaces old all at once, or not at all | `promote` | Built, v0.6 | Platform |
| Service-level objectives | Targets for reliability, measured in public | Fresh within 30 hours; 95% of runs succeed ([status](https://grumble.mprathi.com/status)) | Built, v0.6 | Platform |
| Postmortems | Writing up a failure without blame, with fixes | [postmortems/](postmortems/) | Built, v0.6 | Platform, product |
| CI | Every change checked automatically before it merges | [ci.yml](../.github/workflows/ci.yml): lint, types, tests, the pipeline on sample data, browser and accessibility tests, secret scan | Built, v0.1 | Platform |
| Alerting | Telling someone when a run fails | A notice on the home page after a failed or late run ([#155](https://github.com/mprathirao-stack/grumble-data-platform/issues/155)) | Built | Platform |
| Environments | Separate dev and production data | Two data folders: the scheduled run's and `data-dev/` for local work, filled by `grumble dev-copy` ([devcopy.py](../src/grumble/devcopy.py)) | Built, v0.13.0 | Platform |
| Backup and restore | Proving a backup can be brought back | `grumble restore-drill`: an archived copy restored from Drive, checked by MD5 and SHA-256 and rebuilt into the same bronze ([restore.py](../src/grumble/restore.py), [operations](operations.md#restore-drill)) | Built, v0.14.0 | Platform |
| Cost and performance | What each run costs in time and disk | Seconds, disk reads and writes per step and the data folder's size, charted on the status page; history models reused when unchanged (build 102 s to 11 s) ([operations](operations.md#what-a-run-costs)) | Built, v0.16.0 | Platform |
| Infrastructure as code | Hosting set up from files, not clicks | The Worker, its settings and domain in [web/cloudflare.config.ts](../web/cloudflare.config.ts); a recreate drill rebuilds a copy in 29 s ([operations](operations.md#recreate-the-hosting)) | Built, v0.17.0 | Platform |
| Streaming | Processing events as they happen instead of in daily batches | Each copy's changes replayed through Kafka (Redpanda), counted per company as a stream, equal to the batch counts ([streaming](streaming.md)) | Built, v0.47 | Streaming |

### Showing it

| Concept | In plain words | Where to see it in Grumble | Status | Area |
|---|---|---|---|---|
| Serving small files | Precomputing results so the site needs no database | `publish` writes `site.json` and Parquet ([publish.py](../src/grumble/publish.py), [D6](decisions.md)) | Built, v0.1 | Data engineering, BI |
| Dashboard | Charts that answer known questions | The [home page](https://grumble.mprathi.com) | Built, v0.1 | BI |
| Accessible charts | Every chart readable without colour or a mouse | A table view for every chart, checked by axe in CI | Built, v0.1 | BI |
| Data documentation | What each table and column means, published | [Warehouse docs](https://grumble.mprathi.com/data/dbt/) | Built, v0.2 | Analytics engineering |
| Company pages | Drilling from the whole into one entity | One page per company with enforcement on its timeline ([company pages](company-pages.md)) | Built, [#53](https://github.com/mprathirao-stack/grumble-data-platform/issues/53) | BI |
| BI tool | Self-serve filtering on governed metrics | A dashboard page on the semantic layer ([dashboard](https://grumble.mprathi.com/dashboard)) | Built, [#58](https://github.com/mprathirao-stack/grumble-data-platform/issues/58) | BI |
| Self-serve access | Letting people take or query the data themselves | [Downloads](https://grumble.mprathi.com/tables) ([#38](https://github.com/mprathirao-stack/grumble-data-platform/issues/38)) and [SQL in the browser](https://grumble.mprathi.com/sql) ([#37](https://github.com/mprathirao-stack/grumble-data-platform/issues/37)) | Built | BI |

### Understanding it

| Concept | In plain words | Where to see it in Grumble | Status | Area |
|---|---|---|---|---|
| Descriptive analysis | What happened, counted carefully | Eight findings in the [report](https://grumble.mprathi.com/findings) ([findings.py](../notebooks/findings.py), [D12](decisions.md)) | Built, v0.5 | Data analysis |
| Normalising | Comparing shares, not raw counts | Growth measured against each company's own history (finding 1) | Built, v0.5 | Data analysis |
| Stating caveats | Saying what the data cannot show | Each finding's limits, and "complaints are not a sample" | Built, v0.5 | Data analysis |
| Confidence intervals and effect sizes | How big a difference is and how sure we are | Added to every comparison in the report (`src/grumble/stats.py`) | Built, [#54](https://github.com/mprathirao-stack/grumble-data-platform/issues/54) | Data analysis |
| Event study (difference-in-differences) | Comparing a group before and after an event against similar groups without it | Complaints before enforcement, against peer companies ([results](before-enforcement.md)) | Done, [#36](https://github.com/mprathirao-stack/grumble-data-platform/issues/36) | Data analysis, data science |
| Backtesting | Testing a signal on the past to see if it would have worked | An early-warning signal against past actions ([results](early-warning.md)) | Built, [#56](https://github.com/mprathirao-stack/grumble-data-platform/issues/56) | Data science |
| Time series and forecasting | Trend, season and a forecast against a simple baseline | Daily complaint volume ([forecast](forecast.md)) | Built, [#41](https://github.com/mprathirao-stack/grumble-data-platform/issues/41) | Data science |
| Segmentation | Finding natural groups | Companies by complaint profile, k-means checked for stability ([companies grouped by their complaints](segments.md)) | Built, [#61](https://github.com/mprathirao-stack/grumble-data-platform/issues/61) | Data science |

### Models and AI

| Concept | In plain words | Where to see it in Grumble | Status | Area |
|---|---|---|---|---|
| Classification with a rare outcome | Predicting yes/no when "yes" is uncommon, judged fairly | Which complaints get a late response ([late responses](late-response.md)) | Built, [#40](https://github.com/mprathirao-stack/grumble-data-platform/issues/40) | Data science |
| Experiment tracking and model cards | A record of every training run, and a plain sheet on what a model is for | Every run logged in MLflow; the late-response model's card ([model card](model-card.md)) | Built, [#59](https://github.com/mprathirao-stack/grumble-data-platform/issues/59) | ML engineering |
| Model serving and drift | Scoring new data daily and noticing when it changes | The daily `score` step, with calibration and drift checks ([scoring every day](late-response.md#scoring-every-day)) | Built, [#60](https://github.com/mprathirao-stack/grumble-data-platform/issues/60) | ML engineering |
| LLM extraction with an evaluation | A language model filling fields from documents, scored against an answer key | Enforcement orders read by a local open model, checked by a second ([results](order-reading.md)) | Done, [#62](https://github.com/mprathirao-stack/grumble-data-platform/issues/62) | AI engineering |
| Embeddings | Turning text into numbers so similar texts sit close together | Themes in the enforcement actions, by similarity to a codebook of conduct ([themes](themes.md)) | Built, [#63](https://github.com/mprathirao-stack/grumble-data-platform/issues/63) | AI engineering |
| Text-to-SQL on governed metrics | Answering plain-English questions through defined metrics | "Ask Grumble": a local model fills in a query form that MetricFlow runs, scored on 60 questions ([Ask Grumble](ask.md)) | Built, [#64](https://github.com/mprathirao-stack/grumble-data-platform/issues/64) | AI engineering |
| Semantic search and vector storage | Finding text by meaning rather than exact words, with the vectors kept in the database | Searching the enforcement orders, scored on 30 test searches ([results](order-search.md)) | Done, [#75](https://github.com/mprathirao-stack/grumble-data-platform/issues/75) | AI engineering |
| Retrieval-augmented generation (RAG) | A model answering only from passages it retrieved, and citing them | Cited answers about the enforcement orders ([results](order-answers.md)) | Done, [#76](https://github.com/mprathirao-stack/grumble-data-platform/issues/76) | AI engineering |
| Hallucination checks | Testing whether a model's answer is supported by its sources, and whether it admits when it doesn't know | Unanswerable questions in the RAG evaluation ([results](order-answers.md)); every number in the company summaries checked against the page ([company pages](company-pages.md#the-written-summary)) | Built, [#76](https://github.com/mprathirao-stack/grumble-data-platform/issues/76), [#78](https://github.com/mprathirao-stack/grumble-data-platform/issues/78) | AI engineering |
| Agents with tools | A model that calls tools (read logs, run a query) to work something out | Draft incident summaries when a check fires | Planned, [#77](https://github.com/mprathirao-stack/grumble-data-platform/issues/77) | AI engineering, platform |
| Fine-tuning (LoRA) | Training a small set of extra weights so a model gets better at one task | A 4-billion-parameter model trained on 100 orders, scored against itself untrained and the large model ([results](order-finetune.md)) | Done, [#79](https://github.com/mprathirao-stack/grumble-data-platform/issues/79) | AI engineering, ML engineering |

### Running it as a program

| Concept | In plain words | Where to see it in Grumble | Status | Area |
|---|---|---|---|---|
| Problem statement and success metrics | Why the work exists and how to tell it worked | [One-pager](one-pager.md) | Built, v0.8 | Product |
| Decision records | Each choice written down with its alternatives | [Decision log](decisions.md) | Built, v0.2 | Product |
| Roadmap and milestones | What comes next and in what order | [Roadmap](roadmap.md), [milestones](https://github.com/mprathirao-stack/grumble-data-platform/milestones), [board](https://github.com/users/mprathirao-stack/projects/1) | Built, v0.2 (by area in v0.11) | Product |
| Scope and non-goals | What the project will not do, and why | [Roadmap, out of scope](roadmap.md#out-of-scope) | Built, v0.2 | Product |
| Release notes | What changed in each release | [Releases](https://github.com/mprathirao-stack/grumble-data-platform/releases) | Built, v0.1 | Product |
| Results against goals | Did each milestone do what it set out to do? | [Milestone results](milestone-results.md): planned, shipped, numbers, slipped and why, for M1 to M3 | Built, v0.17.1 | Product |

## A learning path

To learn the concepts in the order the data moves, read these in turn. Each step is a real file or
page, small enough to read in one sitting.

1. **Where the data comes from:** the [one-pager](one-pager.md), then [About the data](../README.md#about-the-data).
2. **Getting it in:** [ingest/bulk.py](../src/grumble/ingest/bulk.py) (download and manifest), then
   [ingest/api.py](../src/grumble/ingest/api.py) (incremental loading with dlt).
3. **The lake:** [lake.py](../src/grumble/lake.py) and decision [D9](decisions.md) (why Iceberg).
4. **Cleaning:** [stg_complaints.sql](../transform/models/staging/stg_complaints.sql), then the
   product seed [product_families.csv](../transform/seeds/product_families.csv).
5. **The star schema:** [fct_complaints.sql](../transform/models/marts/fct_complaints.sql) and the
   [diagram above](#the-warehouses-tables-and-how-they-join).
6. **History:** [dim_complaint_history.sql](../transform/models/marts/dim_complaint_history.sql) and
   decision [D7](decisions.md).
7. **Tests and contracts:** [_marts.yml](../transform/models/marts/_marts.yml) (tests next to each
   column), then [contracts/site.schema.json](../contracts/site.schema.json).
8. **Running it daily:** [grumble_daily.py](../orchestration/dags/grumble_daily.py), then
   [operations](operations.md) and one [postmortem](postmortems/).
9. **Showing it:** [publish.py](../src/grumble/publish.py), then the [live site](https://grumble.mprathi.com).
10. **Analysis:** the [findings report](https://grumble.mprathi.com/findings), then its source
    [findings.py](../notebooks/findings.py).
11. **What's next:** the [roadmap](roadmap.md) and the [board](https://github.com/users/mprathirao-stack/projects/1).

To try it yourself, `uv sync && uv run pytest` runs the whole pipeline on a small synthetic sample,
with no download ([Run it in 60 seconds](../README.md#run-it-in-60-seconds)).
