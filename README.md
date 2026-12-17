# Grumble: an open-source data platform for consumer-finance complaints

[![ci](https://github.com/mprathirao-stack/grumble-data-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/mprathirao-stack/grumble-data-platform/actions/workflows/ci.yml)

Grumble turns the CFPB's public complaint database (19.9 million rows, 8,271 companies) into a tested
lakehouse, a star-schema warehouse and a public website. The daily pipeline uses only open-source tools,
and every AI job runs on open models hosted on the project's own machine, with no outside AI service.
It is built for anyone who wants to see what consumers complain about, and for the people who
build data platforms and want to see one done in the open.

![The Grumble home page: what the project is, 19.9 million complaints on record, and what it does in four steps, the last being that it runs its own AI models](docs/img/home-light.png)

**Live site:** [grumble.mprathi.com](https://grumble.mprathi.com) (Cloudflare Workers, free tier) ·
**[Findings report](https://grumble.mprathi.com/findings)**: what the data shows, every number computed ·
**[Weekly review](https://grumble.mprathi.com/reviews)**: what happened each week, every number checked ·
**[AI quality](https://grumble.mprathi.com/quality)**: how well the AI does each of its jobs, mistakes included ·
**[Approval desk](https://grumble.mprathi.com/desk)**: how AI drafts tasks, requirements and code, and how a person checks them  ·
**[Status](https://grumble.mprathi.com/status)**: the daily run, its objectives and every recent run ·
**[Dashboard](https://grumble.mprathi.com/dashboard)**: the metrics filtered by year, product, state and company ·
**[From raw to finished](https://grumble.mprathi.com/journey)**: real complaints followed from the CFPB's file to the site's numbers, and the harder steps explained ·
**[Download the tables](https://grumble.mprathi.com/tables)** as Parquet and CSV, or
**[query them with SQL](https://grumble.mprathi.com/sql)** in the browser.

New to data? [Grumble explained from scratch](docs/from-scratch.md) starts from zero and explains each step, tool and
concept in plain words. The [guide](docs/guide.md) links every page and shows where each data concept appears in the project.

## Why I built this

Teams that run on data need three things they rarely get together: data that lands reliably every
day, numbers that reconcile from raw file to dashboard, and a clear record of what ran and whether
it passed. The CFPB complaint database is a good, honest test of all three: it is large, public, it
changes after publication, and its categories have been renamed four times since 2011. Grumble is
the platform I would want a team to own, at a scale one person can run and explain.

It covers the whole job of a **data platform**: ingestion, a lake and a warehouse, data quality,
change history, governance, and the product decisions around them.

## What I decided

1. **A medallion lake, then a Kimball warehouse.** Bronze keeps every row exactly as published (all
   text, plus load metadata and the file's SHA-256) in an **Apache Iceberg** table, one commit per
   CFPB release; silver types and cleans it, gold is a star schema. Any number on the site can be
   traced back to a specific downloaded file, and the warehouse rebuilt from any past commit.
2. **Rust-first engines, no JVM by default.** DuckDB and Polars do the work on one machine in
   seconds. The same PySpark code runs on Sail locally and on real Spark only in CI; on 19 million
   complaints, the [engine benchmark](docs/engine-benchmark.md) found one machine enough.
3. **Tests that refuse to publish.** dbt runs 77 data tests, including reconciliation checks that row
   counts and totals match between layers, and a type 2 history check. If one fails, nothing reaches
   the website.
4. **A contract between pipeline and site.** The site's data shape is a zod schema; its JSON Schema
   is committed, and the Python pipeline validates every file it publishes against it. Drift between
   the two fails CI.
5. **Keep the history the CFPB doesn't.** The CFPB publishes only the current file, so Grumble stores
   a copy every day (after the first, as only its changes), backfills older ones from the Internet
   Archive, and builds a type 2 history of every complaint from them.
6. **Two sources, cross-checked.** A daily dlt pull from the CFPB's API adds the time of day and is
   reconciled against the bulk file complaint by complaint; dates that disagree fail the build.
7. **Run it like a service.** Airflow runs the pipeline every morning from the newest *release*
   only, deploys new data only after every test passes, and publishes a status page with two
   service-level objectives, failures included. When a run fails, a local model drafts the likely
   cause there, citing the log lines it read. Real incidents get a short postmortem.
8. **Be honest about late data.** The CFPB publishes a complaint only once the company responds or
   15 days pass, so recent days always look low. Grumble shades them as "still arriving" instead of
   hiding them, and leaves the partial month out of long-run charts.
9. **Self-host the AI.** Qwen4-35B-A3B reads legal orders, writes the weekly review and explains
   failed runs; Gemma 4 26B checks what it read; bge-small-en-v1.5 does the searching by meaning. All
   three are open models on one local machine, so nothing they read leaves it, a test costs nothing to
   rerun, and scores stay comparable because the model changes only when I change it. The cost is
   running the machine, and a smaller model than the largest paid ones. An outside AI assistant
   wrote the tests' right answers, and the [AI quality](https://grumble.mprathi.com/quality) page
   says so.

## Results so far (real data, Dec 2025 to Dec 2026)

| Step | What it does | Time on one machine |
|---|---|---|
| Fetch | Downloads the 377 MB bulk file only if it changed; records size and SHA-256 | ~6 s |
| Bronze | 19,739,532 rows to Parquet (zstd), all columns kept as text | ~10 s |
| Lake | Four releases (67,731,745 rows) registered in Iceberg in place, no rewrite | < 1 s |
| Backfill | Three past copies from the Internet Archive (Dec 2025, Aug and Oct 2026) | download-bound |
| API pull | 625,042 complaints from the last 30 days, in pages of 10,000 | ~9 min, waiting on the API |
| Enforcement | 386 CFPB enforcement action pages read and parsed, weekly | ~10 min, one page every 1.5 s |
| Warehouse | dbt loads 4 seeds, builds 18 models and runs 77 data tests on four snapshots, all passing | ~1 min (DuckDB capped at 16 GB) |
| Publish | Small files for the site, each checked under 5 MB and against the contract | < 1 s |

What the data showed (the [findings report](https://grumble.mprathi.com/findings) has more,
rebuilt from the warehouse with every release):

- **Complaints change after publication.** Between Dec 7, 2025 and Dec 9, 2026, 744,811 complaints
  changed (mostly "In progress" to closed), 11,423 moved to a different company name, and 90,113
  disappeared. Even in a seven-week gap, about 545,000 changed and 55,000 disappeared.
- **The two sources agree.** All 624,255 complaints received Nov 10 to Dec 8, 2026 appear in both
  the API pull and the bulk file, with the same date and the same company response.
- **Enforcement actions, read and matched.** The CFPB's 386 public actions (July 2012 to August
  2025) state $5.36 billion in civil penalties and $11.9 billion in redress ordered. 215 of them
  match at least one of 177 complaint companies. A data test caught a typo in the source: one
  page says "$950,000 million" where the court's order says $950,000.
- **Complaints arrive on a weekly rhythm.** About 26,000 a weekday (31,500 on Tuesdays) against
  6,600 to 10,200 on weekend days, peaking mid-afternoon Eastern time.

Timings are from local runs and vary by machine.

## Tech stack

Python 3.14 with uv, ruff and ty · DuckDB · Polars · dbt-core + dbt-duckdb · dlt · Apache Iceberg
(PyIceberg) · Apache Airflow · Beautiful Soup + Pydantic · marimo + Altair · Parquet · pytest ·
vLLM with Qwen4-35B-A3B and Gemma 4 26B, self-hosted ·
TypeScript, TanStack Start, React, Tailwind and shadcn/ui on Cloudflare Workers · Recharts · zod ·
Playwright + axe · GitHub Actions.

## Run it in 60 seconds

On the small synthetic sample (no download), the whole pipeline runs as a test:

```sh
uv sync && uv run pytest          # bronze -> dbt build (all tests) -> publish -> contract check
cd web && bun install && bun run dev
```

On the real data (a 377 MB download, about a minute end to end). Local commands use `data-dev/`;
the scheduled run has its own folder (see [operations](docs/operations.md)):

```sh
uv run grumble fetch && uv run grumble bronze    # bronze also commits the release to the lake
uv run grumble api                # optional: the last 30 days from the API (about 9 minutes)
uv run grumble enforcement        # optional: the CFPB's enforcement actions (about 10 minutes)
uv run dbt build --project-dir transform --profiles-dir transform
uv run dbt docs generate --project-dir transform --profiles-dir transform --static --target-path target/docs
uv run grumble publish && uv run grumble report   # site data, then the findings page
```

The scheduled run uses the same commands, one per Airflow task: `grumble preflight`, `fetch`,
`bronze`, `api`, `check`, `enforcement`, `build`, `publish`, `report`, `promote`, `status`, then `drive` (a cold
archive of the raw files on Google Drive) and `prune` (see [operations](docs/operations.md)).
To try the DAG: `cd orchestration && uv sync && uv run pytest`.

Time travel: `uv run grumble lake` lists the lake's commits; rebuild the warehouse as it was after
any of them with `uv run dbt build --project-dir transform --profiles-dir transform --vars '{lake_snapshot_id: <id>}'`.

## How it works

```mermaid
flowchart LR
  subgraph Sources
    A[Bulk file<br/>complaints.csv.zip]
    B[Complaint search API]
    C[Enforcement action pages]
    D[Internet Archive<br/>past copies]
    R[FDIC deposits,<br/>Census population]
  end
  subgraph Lake["Lake (bronze)"]
    E[Raw files + manifests<br/>ingest/bulk.py]
    F[Iceberg table<br/>bronze.complaints<br/>lake.py]
    G[API rows<br/>ingest/api.py, dlt]
    H[Nested action records<br/>ingest/enforcement.py]
    S[Banks and states<br/>ingest/fdic.py, census.py]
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
  R --> S --> I
  I --> J --> K --> L --> O
  J --> M --> O
  J --> N --> O
  P[Airflow, daily 11:30 UTC] -.runs every step.-> E
  P -.-> L
  P -.writes.-> Q[status.json] --> O
```

The [guide](docs/guide.md) has the warehouse's table diagram, a link to every page, and where each
data concept (built or planned) shows up in the project.

1. **Fetch** asks the CFPB server whether the file changed (`Last-Modified`). If it did, it streams
   the zip to disk, checks its length and records a manifest with its SHA-256.
2. **Bronze** unzips it and writes one Parquet file per snapshot, every column as text, so nothing
   is lost to a wrong type guess. It fails loudly if an expected column disappears. After the first
   copy it keeps only the changes since the copy before (new, changed and removed complaints), and
   only after checking that they rebuild the downloaded file exactly: a daily copy takes about
   0.3 MB instead of 175 MB. The file is then registered in the Iceberg table `bronze.complaints`
   as one commit, without being rewritten.
3. **Backfill** (optional) adds past copies of the bulk file from the Internet Archive, dated by the
   CFPB's own release date, while the lake holds only full copies.
4. **API pull** (`grumble api`, dlt) reads the last 30 days from the CFPB's search API and merges
   them on complaint ID; dlt remembers where the last run got to.
5. **Enforcement** (`grumble enforcement`, weekly) reads the CFPB's enforcement action pages into
   nested records: dates, status, products, documents, and each dollar amount with its kind and
   the sentence it came from. `grumble match` proposes which complaint companies each action names;
   a person reviews the close calls ([enforcement actions](docs/enforcement.md)).
6. **Silver** types the newest snapshot (`stg_complaints`), every change to every complaint
   (`stg_complaint_changes`, with `complaints_as_of(day)` to rebuild any copy), the list of copies
   (`stg_copies`) and the API rows (`stg_api_complaints`).
7. **Gold** is a star schema: `fct_complaints` with company, product and date dimensions, plus a
   monthly aggregate. Seeds map 21 CFPB product names across four taxonomy eras to stable families.
   Beside it: the type 2 history, what changed between snapshots, the API-to-file reconciliation,
   and the enforcement actions with the complaint companies they match.
8. **Publish** writes the few small files the website reads, validates them against the contract,
   and records the dbt run (models, tests, timings) so the site shows how its own numbers were made.
9. **Every morning** Airflow runs steps 1, 2, 4 to 8 and the findings report, swaps the new data in
   whole, writes the run's status and deploys. A failed step stops the data; the status still ships.
   Downloaded files are copied to a Google Drive archive (checked by MD5) before they are deleted.

## Project docs

- [Guide](docs/guide.md): every page in one place, how the pieces fit together, and each data
  concept with where it appears in Grumble, built or planned. Start here.
- [One-pager](docs/one-pager.md): the problem, the users, success metrics and scope.
- [Progress board](https://github.com/users/mprathirao-stack/projects/1): every issue as Next, Later or
  Done, filterable by area or milestone.
- [Roadmap](docs/roadmap.md): what Grumble covers in each area of data work (engineering, analytics, BI,
  data science, ML, AI, governance, platform, streaming, product), the ideas for each, and
  milestones M1 to M8.
- [Decision log](docs/decisions.md): what was decided, what else was considered, and why.
- [Enforcement actions](docs/enforcement.md): where they come from, how the money is read, and
  how actions are matched to complaint companies.
- [Table specs](docs/table-specs.md): what each table the site reads promises, and what counts as a
  breaking change.
- [Operations](docs/operations.md): the daily run, its objectives, settings, what to do when it
  fails, and [postmortems](docs/postmortems/).
- [Model card](docs/model-card.md): the late-response model's use, data, scores against its
  baseline and limits. Every training run is logged to MLflow.
- [Findings](notebooks/findings.py): a marimo notebook over the warehouse, exported with the site
  (code hidden) to `/data/findings/`. It runs in CI on the synthetic sample.
- Warehouse docs (dbt): every table and column, its tests, its SQL and the lineage graph, published with
  the site at `/data/dbt/`. Column definitions live once in [`transform/models/columns.md`](transform/models/columns.md).

## About the data

Source: the CFPB's [Consumer Complaint Database](https://www.consumerfinance.gov/data-research/consumer-complaints/),
which the CFPB says is "freely available for anyone to use, analyze, and build on." Grumble is not
affiliated with the CFPB.

- 19.7 million complaints about 8,259 companies, received from December 2011 to December 2026,
  updated daily. 83% are about credit reporting.
- A complaint is published after the company responds or after 15 days, whichever comes first.
  Complaints the CFPB refers to other regulators (such as those about banks under $10 billion in
  assets) are never published.
- It is not a statistical sample, and a complaint is one person's account, not a finding about a company.
- The CFPB removed consumer narratives in 2026; Grumble never stores them.

[About the data](docs/about-the-data.md) explains every field, how a complaint gets into the
database, what it leaves out, how it has changed since 2011, and how Grumble handles each limit.

## License

MIT
