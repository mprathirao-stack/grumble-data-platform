# Plan: Grumble, an open data platform for CFPB consumer complaints

Status: draft plan, 2026-12-09. Local only, no repo yet.

## One line
An end-to-end, open-source data platform that ingests every public CFPB consumer complaint (about 19.7M
rows, updated daily) and CFPB enforcement actions, models them into a warehouse, and serves a fast,
free web app that answers: **do complaints against a company rise before the CFPB takes action?**

## Who it is for
- **Recruiters (30 seconds):** a live site, a green daily pipeline, a clear diagram, familiar keywords
  (Spark, Airflow, dbt, Iceberg, SQL, Python, NoSQL, CI/CD).
- **Hiring managers (5 minutes):** the decision log, the data-quality and change-tracking story, honest
  limits of the data.
- **Roles it speaks to:** data engineer, analytics engineer, data platform TPM / technical PM, risk and
  compliance data roles in financial services.

## The question and its honest limits
- Complaints are not a statistical sample; the CFPB says so. Compare companies only after normalising
  (share of a company's own history, not raw counts). Any "rise before enforcement" finding is
  correlation, shown with the caveat on the page.
- Coverage differs by product start date, and complaints referred to other regulators are excluded.

## Sources (all public domain / CC0)
| Source | Shape | How it arrives |
|---|---|---|
| Bulk complaints file (`complaints.csv.zip`, ~377 MB zipped, 15 columns) | **Structured** | Daily download, skipped if `Last-Modified` is unchanged |
| Complaint search API (no auth, `search_after` paging) | **Semi-structured JSON** | Daily pull of a rolling window for fresh and still-"In progress" complaints |
| CFPB enforcement actions (HTML pages + PDF consent orders) | **Unstructured** | Scrape the index politely, download PDFs, extract text, store as documents |

Notes from research: narratives, "consumer disputed" and consent were removed in 2026; the JSON bulk file
is gone; there is no per-record last-updated field, so changes are found by diffing.

## Pipeline map (every stage of a data platform)
| Stage | What happens | Tool (licence) |
|---|---|---|
| Source and ingest | Bulk file + API JSON, incremental, schema drift handled | **dlt** (Apache 2.0), httpx |
| Unstructured extract | Enforcement HTML/PDF → text → nested documents | pypdf / pdfplumber, BeautifulSoup |
| Document store (NoSQL) | Enforcement actions as documents | **FerretDB 2** (Apache 2.0) on PostgreSQL + DocumentDB (MIT), pymongo |
| Object storage | The lake on the S3 API, same code paths as AWS S3 | **SeaweedFS** (Apache 2.0), in Docker |
| Data lake (bronze) | Raw files and raw JSON kept as-is, plus Iceberg tables with snapshots | **Apache Iceberg** with the **Lakekeeper** REST catalog (Rust, Apache 2.0); PyIceberg and DuckDB as clients |
| Batch processing | Full-history dedupe and change detection over 19.7M rows | **DuckDB** and **Polars** (MIT); one PySpark job run on **Sail** (Rust, Spark Connect, no JVM) and on Apache Spark in CI |
| Clean (silver) | Types, nulls, product-taxonomy mapping across years, company-name normalisation | **dbt-core 1.12** + dbt-duckdb, **DuckDB 2.0** |
| Warehouse (gold) | Star schema: `fct_complaints`, `dim_company`, `dim_product`, `dim_date`, `dim_geo`, SCD2 complaint status history, `fct_enforcement_actions` | dbt |
| Entity resolution | Match enforcement-action companies to complaint companies | dbt + a small Python matcher, reviewed match table |
| Data quality and contracts | dbt tests, model contracts, source freshness, row-count reconciliation bronze→gold | dbt |
| Orchestration | One DAG: ingest → lake → transform → test → publish | **Airflow 3.4**; daily run on a GitHub Actions schedule via `dag.test()` |
| Observability and lineage | Run log table: rows in/out, test results, freshness, duration; dbt docs lineage | dbt docs, our own run table |
| Serving | Gold Parquet (small, partitioned) + per-company JSON | Cloudflare Workers static assets, **Workers KV** |
| Web app | Dashboard, company pages, in-browser SQL, pipeline health | Vite + React + Tailwind + shadcn, DuckDB-WASM |
| Analysis | Profiling notebook; story notebook | **marimo** |
| Infra as code | Cloudflare KV namespace and Worker config | **OpenTofu 1.13** (MPL 2.0) |
| CI/CD | Lint, type-check, unit tests, dbt build on a sample, deploy | GitHub Actions, uv, ruff, ty, pytest |
| Streaming (stretch) | Replay daily changes as events through a topic | Apache Kafka (KRaft), local only |

## Data types handled
- **Structured:** the bulk CSV → typed columns → star schema.
- **Semi-structured:** API JSON kept raw in bronze; flattened by dlt into parent/child tables; unpacked
  in dbt with DuckDB JSON functions; schema drift recorded.
- **Unstructured:** enforcement PDFs and pages → text → extracted fields (date, company, penalty, laws
  cited) → documents in FerretDB → lake → warehouse columns.
- **NoSQL:** document store for nested enforcement records (the shape fits; no fixed schema up front);
  key-value (Workers KV) for ready-to-serve company profiles. The warehouse stays relational because the
  questions are joins and aggregates.

## Tooling decisions already made (see research, 2026-12-09)
- **Python 3.14**, not 3.15: Airflow 3.4 and dlt exclude 3.15 (a dependency reason, allowed by the house rules).
- **Rust/single-node engines first:** DuckDB (via dbt) and Polars do the work; 19.7M rows / 6 GB fits one machine.
  Spark knowledge is shown with real PySpark code run on **Sail** (Apache 2.0, Rust on DataFusion/Arrow, pre-1.0,
  so kept to one job) and on Apache Spark 4.1 in CI only (Java there via `actions/setup-java`; no Java locally).
  A benchmark page times one transform on DuckDB, Polars, Sail and Spark; the decision log explains
  "why this isn't a Spark pipeline, and when it should be".
- **uv project** at the root (`src/grumble/`: ingest, extract, Python logic) with the dbt project in
  `transform/`. A uv workspace shares one lock, so if Airflow's pins conflict it becomes its own uv project in
  `orchestration/`. `web/` is a bun project.
- **Iceberg REST catalog (Lakekeeper) on S3-API storage (SeaweedFS):** DuckDB can only write Iceberg through a
  REST catalog backed by S3/GCS, and dlt's default in-memory catalog would recreate tables each run. DuckDB's
  Iceberg writer has no MERGE INTO, so upserts go through PyIceberg (or Polars). MinIO is out: its community
  edition was archived in 2026.
- **Cloudflare free tier only:** R2, Basin Catalog / Basin SQL (formerly R2 Data Catalog / R2 SQL) need a card;
  Basin Pipelines needs Workers Paid. So the full lake stays on the local machine and only gold
  data is published. Static assets don't support range requests, so gold Parquet files stay a few MB each.
- **dbt-core over SQLMesh:** far more common in postings. **Airflow over Dagster:** same reason.
- **FerretDB over MongoDB:** MongoDB's SSPL is not an OSI licence; FerretDB speaks the same protocol.

## Milestones
- **M1: thin slice (about 3 days).** Download bulk file → bronze Parquet → dbt silver/gold on DuckDB with
  tests → small gold Parquet → a first web page with a few charts and pipeline stats. README first
  screen, CI green, live on Cloudflare.
- **M2: incremental and history.** Daily API pull with dlt; Iceberg bronze with snapshots; diff by
  `complaint_id` + hash of mutable fields; SCD2 status history via **dbt snapshots** and **incremental dbt
  models** (e.g. time from "In progress" to closed); **hosted dbt docs** at `/docs`; **Findings** report v1.
  **Cold archive:** raw snapshot zips older than ~14 days move to Google Drive with **rclone** (MIT),
  keeping only recent snapshots and the Iceberg tables on local disk; restore is one rclone command.
  The remote is configured outside the repo (`GRUMBLE_ARCHIVE_REMOTE`), so no account details are committed.
- **M3: operations, engines and orchestration.** **SLOs + public status page**; **postmortems** for real
  incidents; data-product specs per gold table; Polars diff job; the same PySpark job on Sail and Spark; engine benchmark page; Airflow DAG; scheduled run;
  run-log table and Pipeline health page.
- **M4: unstructured + NoSQL.** Enforcement-action extractor → FerretDB → lake → warehouse; entity
  resolution; "complaints before enforcement" company pages; KV company profiles.
- **M5: polish.** In-browser SQL, marimo story notebook, OpenTofu, docs (PRD, decision log, roadmap),
  résumé bullet and LinkedIn blurb, screenshots.
- **Stretch:** Kafka replay of daily changes.

## More ingestion patterns (sources checked live 2026-12-09)
| Pattern | Source | Notes |
|---|---|---|
| Conditional bulk download | CFPB `complaints.csv.zip` (377 MB zipped, 6.0 GB unzipped) | Skip if `Last-Modified` unchanged; checksum; keep raw |
| Paginated REST, incremental | CFPB search API | `search_after` paging, no key |
| Snapshot-diff CDC | Day-over-day bulk files | No per-record updated-at field upstream |
| Historical backfill | Internet Archive: 49 captures of the bulk file, 2020-02 to 2026-10 | One at a time, keep only structured columns (drop narratives), delete the zip; skip truncated captures (2022-05-16, one 2024-11-28 copy); gaps Jun-Nov 2025 and Dec 2025-Aug 2026 |
| Log-based CDC | Debezium on a small Postgres review queue (human confirms company matches) | Debezium → Kafka → Iceberg |
| Streaming | Kafka topic of daily change events | Local only |
| Scraping + PDF | CFPB enforcement actions (`/enforcement/actions/?page=N`, detail pages, PDFs) | robots.txt allows `/enforcement/`; rate-limit |
| NoSQL source | FerretDB collection of enforcement documents | dlt MongoDB source |
| Enrichment APIs | FDIC BankFind (keyless, quarterly financials), NCUA call reports (quarterly zips), GLEIF LEI + parents (keyless, CC0) | Normalise by size; resolve legal entities and parents |
| Event data | Federal Register API (CFPB docs, keyless), FRED CSV downloads (keyless: MORTGAGE30US, UNRATE) | Timeline annotations; check PMMS terms before publishing |
| Geospatial | Census cartographic boundaries (state), TIGER ZCTA5 dissolved to ZCTA3 | GeoParquet via DuckDB spatial |
| Needs a decision | Census ACS API (free key now required), SEC EDGAR (User-Agent must carry a contact email) | Key goes in `.env` / CI secret; EDGAR optional |
| Reverse ETL | Workers KV company profiles; static gold files | Within the 1,000 writes/day free limit |

## Features (making it interesting)
- **Early-warning radar**, backtested against enforcement actions: hit rate and lead time, misses shown.
- **History the CFPB doesn't keep:** daily Iceberg snapshots (plus the archive backfill) → status-change
  history and an "as of" time-travel slider.
- **Today in complaints:** a daily change log and RSS feed.
- **Fair report cards:** per $1B deposits (FDIC/NCUA), peer comparison, response speed.
- **Annotated timeline:** rates, CFPB rules, enforcement actions, notable events.
- **Dataset archaeology:** timeline of the CFPB's own changes to the dataset (fields removed in 2026).
- **Pipeline control room:** DAG status, row counts, test badges, a log of real data-quality catches.
- **Ask the warehouse:** in-browser SQL with an example gallery.
- Tone: neutral and factual. Complaints are not proof of wrongdoing; no "worst bank" rankings.

## Design (family with the other demos)
- Same base as the pinned demos: Vite + React + Tailwind v4 + shadcn, shared `--chart-1..5` palette.
- Own identity in the same pattern: a mascot in the family style (Grumble: a small, friendly grumbling
  envelope; grumpy-cute, never angry at anyone), an unused brand hue (amber on charcoal), its own display font
  (e.g. Instrument Sans) + a mono for numbers, `grumble.` on the personal domain (ask before deploying).
- Refero references (patterns, not copies): Hex (warm paper, annotation marks) for story/method pages;
  n8n / Fingerprint insights (KPI strip → wide chart → table) for the control room; Perplexity Finance
  company page for report cards; Clay "serendipity" big live numbers for the landing hero.
- marimo story notebook exported as html-wasm at `/story`, themed with the same CSS via `css_file`.

## Open-source first (proprietary tool → what Grumble uses)
| Usual tool in postings | Open-source equivalent here (licence) |
|---|---|
| Snowflake / BigQuery / Databricks SQL | DuckDB (MIT) on Apache Iceberg; optional Trino (Apache 2.0) for distributed SQL |
| Databricks / EMR Spark | Apache Spark (CI) and Sail (Rust, Apache 2.0) running the same PySpark code |
| AWS S3 | SeaweedFS S3 API (Apache 2.0) |
| AWS Glue Data Catalog / Unity Catalog | Lakekeeper Iceberg REST catalog (Rust, Apache 2.0) |
| Looker / Power BI semantic model | **dbt MetricFlow** semantic layer (Apache 2.0 since v0.209, Oct 2025): metrics defined once in YAML |
| Power BI / Tableau / Sigma | **Apache Superset** (Apache 2.0), local in Docker, dashboards on the gold tables and the same metrics; dashboard definitions exported to the repo as YAML; screenshots/GIF in the README |
| Tableau self-serve exploration | **Perspective** (FINOS, Apache 2.0) drag-and-drop pivot explorer in the public site (its ~40 MB WASM is over the 25 MiB static-asset limit, so it loads from a CDN) |
| Hosted BI reports | The public site itself; optional **Evidence** (MIT) report pages, BI-as-code built to static files |
| Fivetran / Airbyte Cloud | dlt (Apache 2.0) |
| Confluent / MSK | Apache Kafka (Apache 2.0); Debezium (Apache 2.0) for CDC |
| MongoDB Atlas | FerretDB (Apache 2.0) on PostgreSQL + DocumentDB (MIT) |
| SageMaker / Databricks ML | scikit-learn / LightGBM (BSD / MIT), MLflow (Apache 2.0), FastAPI (MIT) for serving |
| OpenAI / Claude / Gemini APIs | A local open-weights model with an OSI licence (e.g. IBM Granite, Qwen or OLMo, Apache 2.0) via llama.cpp or vLLM; Llama and Gemma licences are not OSI open source |
| Excel / Google Sheets | CSV, XLSX and ODS downloads (open formats; LibreOffice opens all three) |
| Terraform Cloud | OpenTofu (MPL 2.0) |
| Alteryx | dbt + Python (KNIME is GPL but GUI-only; not needed) |

Honest exceptions, kept because recruiters look there or they're free: **GitHub** (code, issues, Actions CI)
and **Cloudflare** (free hosting). No R, Kubernetes, n8n or DVC: each would duplicate something already here
(Python; one machine; Airflow; Iceberg snapshots). The decision log says why.

## M6: data science (after the site is live)
- **Classification:** which complaints get an untimely response (about 0.6%): class imbalance, leakage checks,
  baseline, precision/recall, calibration. scikit-learn / LightGBM, runs tracked in **MLflow**.
- **Serving:** the model behind a small **FastAPI** service in Docker (local; the public site shows results only).
- **Forecasting:** daily complaint volume with weekly seasonality, against a naive baseline.
- **Statistical testing:** before/after a rule change, reported as an effect size with a confidence interval.
- **Probabilistic record linkage:** **Splink** (MIT, DuckDB backend) to match company names across sources.

## M4 additions (enforcement actions)
- **AI-assisted extraction:** a local open-weights model reads each consent order into fields validated by
  Pydantic; low-confidence results go to the human review queue (the Postgres table Debezium streams).
- **Topic grouping:** sentence embeddings (sentence-transformers on **PyTorch**, Apache 2.0 model) to cluster
  actions by theme.
- **Downloads:** CSV / XLSX / ODS for every published table.

## Showcase extras (all in scope; the top five are folded into M2-M3)
- **Run it like a platform:** SLOs (freshness < 36 h, reconciled row counts, tests green) and a public
  status page from the run log; blameless postmortems in `docs/incidents/`; one data-product spec per gold
  table (owner, consumers, SLA, contract, breaking-change policy); GitHub issues, milestones, project board,
  changelog.
- **Testing:** dbt unit tests; an idempotency test (two runs, same result); one JSON Schema for `site.json`
  checked by Python and by the site's zod parser (contract test).
- **Cost and performance:** cost per run (CI minutes, storage bytes), Parquet file sizing and Iceberg
  compaction, `EXPLAIN ANALYZE` before/after an optimisation (ties to real storage-cost work).
- **Lineage:** OpenLineage from Airflow and dbt into Marquez (Apache 2.0), column-level graph.
- **Security:** Dependabot, secret scanning, least-privilege tokens, an SBOM attached to each release.
- **On the public site:** dbt docs at `/docs`; a small read-only data API on Workers with an OpenAPI spec;
  a Findings report (three insights with charts and caveats).
- **Ask Grumble:** natural-language questions answered by a local open model through the MetricFlow
  semantic layer (governed metrics); local, with examples shown on the site.
- **Reach:** devcontainer + Codespaces button; a silent demo GIF; a write-up for LinkedIn; README talk track.

## Non-goals
- No paid cloud services. No visitor uploads. No claims about companies beyond what the data shows.
- No archived consumer narratives (the CFPB withdrew them; republishing personal stories is a bad look).

## Risks
- **Time:** the job search comes first; each milestone must be shippable on its own.
- **Disk:** the local machine has about 59 GB free; keep raw history bounded and out of git.
- **Enforcement extraction quality:** PDFs vary; keep a reviewed match table and label confidence.
- **Source may shrink or stop:** 2026 funding cuts, a states' lawsuit naming the database, and a Fed
  OIG report on disruption. Freshness tests must flag a stale source, and the site shows "last updated".
  Our own snapshots then become the record.
- **Upstream changes:** the CFPB has changed the dataset several times in 2026; source freshness
  tests and schema-drift alerts make that visible instead of silently wrong.
