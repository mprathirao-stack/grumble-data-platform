# Grumble: an open-source data platform for consumer-finance complaints

[![ci](https://github.com/mprathirao-stack/grumble-data-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/mprathirao-stack/grumble-data-platform/actions/workflows/ci.yml)

Grumble turns the CFPB's public complaint database (19.7 million rows, 8,259 companies) into a tested
lakehouse, a star-schema warehouse and a public website, using open-source tools from end to end.
It is built for anyone who wants to see what consumers complain about, and for the people who
build data platforms and want to see one done in the open.

![The Grumble home page: nearly 20 million complaints, the latest 60 days, and the pipeline behind them](docs/img/home-light.png)

**Live site:** coming soon on Cloudflare Workers (free tier).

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
   text, plus load metadata and the file's SHA-256), silver types and cleans it, gold is a star
   schema. Any number on the site can be traced back to a specific downloaded file.
2. **Rust-first engines, no JVM by default.** DuckDB and Polars do the work on one machine in
   seconds; Spark-style code is planned on Sail, with real Spark only in CI. Smaller, faster and
   cheaper, while still showing the Spark API.
3. **Tests that refuse to publish.** dbt runs 21 data tests, including reconciliation checks that row
   counts and totals match between layers. If one fails, nothing reaches the website.
4. **A contract between pipeline and site.** The site's data shape is a zod schema; its JSON Schema
   is committed, and the Python pipeline validates every file it publishes against it. Drift between
   the two fails CI.
5. **Be honest about late data.** The CFPB publishes a complaint only once the company responds or
   15 days pass, so recent days always look low. Grumble shades them as "still arriving" instead of
   hiding them, and leaves the partial month out of long-run charts.

## Results so far (real data, CFPB file of Dec 9, 2026)

| Step | What it does | Time on one machine |
|---|---|---|
| Fetch | Downloads the 377 MB bulk file only if it changed; records size and SHA-256 | ~6 s |
| Bronze | 19,739,532 rows to Parquet (zstd), all columns kept as text | ~10 s |
| Warehouse | dbt loads 2 reference seeds, builds 6 models and runs 21 data tests, all passing | ~4 s |
| Publish | Small files for the site, each checked under 5 MB and against the contract | < 1 s |

Timings are from local runs and vary by machine.

## Tech stack

Python 3.14 with uv, ruff and ty · DuckDB · Polars · dbt-core + dbt-duckdb · Parquet · pytest ·
TypeScript, TanStack Start, React, Tailwind and shadcn/ui on Cloudflare Workers · Recharts · zod ·
Playwright + axe · GitHub Actions.

## Run it in 60 seconds

On the small synthetic sample (no download), the whole pipeline runs as a test:

```sh
uv sync && uv run pytest          # bronze -> dbt build (all tests) -> publish -> contract check
cd web && bun install && bun run dev
```

On the real data (a 377 MB download, about a minute end to end):

```sh
uv run grumble fetch && uv run grumble bronze
uv run dbt build --project-dir transform --profiles-dir transform
uv run dbt docs generate --project-dir transform --profiles-dir transform --static
uv run grumble publish
```

## How it works

1. **Fetch** asks the CFPB server whether the file changed (`Last-Modified`). If it did, it streams
   the zip to disk, checks its length and records a manifest with its SHA-256.
2. **Bronze** unzips it and writes one Parquet file per snapshot, every column as text, so nothing
   is lost to a wrong type guess. It fails loudly if an expected column disappears.
3. **Silver** (`stg_complaints`) types the newest snapshot: dates, booleans, clean names.
4. **Gold** is a star schema: `fct_complaints` with company, product and date dimensions, plus a
   monthly aggregate. Seeds map 21 CFPB product names across four taxonomy eras to stable families.
5. **Publish** writes the few small files the website reads, validates them against the contract,
   and records the dbt run (models, tests, timings) so the site shows how its own numbers were made.

## Project docs

- [Roadmap](docs/roadmap.md): sources, the pipeline, milestones M1 to M6, and what's out of scope.
- [Decision log](docs/decisions.md): what was decided, what else was considered, and why.
- Warehouse docs (dbt): every table and column, its tests, its SQL and the lineage graph, published with
  the site at `/data/dbt/`. Column definitions live once in [`transform/models/columns.md`](transform/models/columns.md).

## About the data

Source: the [CFPB Consumer Complaint Database](https://www.consumerfinance.gov/data-research/consumer-complaints/),
public domain. Grumble is not affiliated with the CFPB. Complaints are not a statistical sample and
are not proof that a company did anything wrong.

## License

MIT
