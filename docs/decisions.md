# Decision log

Short records of the decisions that shape Grumble, newest last. Each says what was decided, what
else was on the table, and why. A decision is changed by adding a new entry, not by editing an old one.

## D1. Medallion lake, then a Kimball star schema (2026-12-09, accepted)

Bronze keeps every row exactly as the CFPB published it (all columns as text, plus the snapshot
date, the file's SHA-256 and the load time). Silver types and cleans. Gold is a star schema
(`fct_complaints` with company, product and date dimensions) plus small aggregates. Considered:
loading straight into typed tables. Rejected because a wrong type guess (a ZIP code read as a
number, a date in a new format) would silently lose data, and because bronze is what lets any
published number be traced back to one specific downloaded file.

## D2. Rust-first engines, no JVM by default (2026-12-09, accepted)

DuckDB and Polars do the work on one machine: 19.7 million rows land in bronze in about 10 seconds
and the warehouse builds in about 4. Spark is the industry default, but at this size it adds a JVM,
a cluster and minutes of start-up for no gain. The Spark API still appears in the project (planned
on Sail, a Rust engine that speaks it, with real Spark in CI) so the skills transfer.

## D3. Data tests gate publishing (2026-12-09, accepted)

`dbt build` runs every model and every test together; if any test fails, `grumble publish` is not
run and the site keeps yesterday's numbers. Reconciliation tests check that no rows are lost or
duplicated between layers (row counts and totals). A stale page is better than a wrong one.

## D4. A typed contract between the pipeline and the site (2026-12-09, accepted)

The site's data shape is a zod schema. Its JSON Schema is generated into `contracts/` and
committed, and the Python pipeline validates every file it publishes against it in CI. Considered:
hand-written docs for the JSON. Rejected because docs drift; a failing test doesn't.

## D5. Show late-arriving data instead of hiding it (2026-12-09, accepted)

The CFPB publishes a complaint once the company responds or 15 days pass, so the last two weeks
always look low and then fill in. Dropping those days hides the newest data; plotting them plainly
suggests a fall that isn't real. The site shades them as "still arriving" and leaves the partial
month out of long-run charts.

## D6. A static site with small published files (2026-12-09, accepted)

The full warehouse (several GB) stays on the pipeline machine. The site, on Cloudflare Workers'
free tier, serves only small files built by `grumble publish`, each capped at 5 MB because static
assets are downloaded whole (no range requests). Considered: a hosted database behind an API.
Rejected for cost, for the free-tier limits, and because every page view would then depend on a
service being up.

## D7. History rebuilt from stored snapshots, not dbt snapshots (2026-12-09, accepted)

Complaints change after publication (responses, categories, even the company), and the CFPB keeps
only the current version. Grumble stores every file it downloads and builds the history from them:
`stg_complaint_versions` (one row per complaint per snapshot, with a fingerprint of the fields that
can change) feeds `dim_complaint_history`, a type 2 dimension with `valid_from`/`valid_to`.
Considered: dbt snapshots, the usual tool. Rejected for this job because a dbt snapshot stamps each
change with the time the job ran, so history backfilled today would be dated today. Building from
immutable snapshot files gives the real dates and can be rebuilt from scratch at any time.
`stg_complaint_versions` is incremental and adds any snapshot it hasn't stored yet, including an
older one backfilled later, which a plain "newer than the last run" filter would miss.

## D8. Backfill history from the Internet Archive (2026-12-09, accepted)

The Wayback Machine holds 49 copies of the bulk file from 2020 to 2026. `grumble backfill`
downloads chosen copies into the same raw layout as live downloads, with a manifest marked
`internet-archive`. The snapshot date is the CFPB's own Last-Modified date recorded by the archive,
not the capture date, so a copy captured days after release is still dated by release. Older
copies have 18 columns. Bronze keeps the extra structured ones (consent, "consumer disputed") and
drops the consumer narratives: the CFPB withdrew them in 2026, and Grumble has no reason to hold
personal stories. Silver reads columns by name, so files of either shape load the same way.

## D9. Iceberg through PyIceberg with a local catalog, not a catalog server (2026-12-09, proposed)

The first design used Lakekeeper (a Rust Iceberg REST catalog) on SeaweedFS object storage. Both need
containers, and giving the pipeline's account Docker access would effectively give it root on the
machine. PyIceberg's SQL catalog (a SQLite file) needs no server and DuckDB reads the tables
directly. The tables are the same open format, so moving to a REST catalog later is a configuration
change, not a rewrite.

## D10. Cold archive of raw files on Google Drive, least privilege (2026-12-09, proposed)

Raw snapshot zips are about 360 MB a day (1–1.6 GB for older copies with narratives). Copies older
than about 14 days move to Google Drive with rclone, keeping recent snapshots and the lake on local
disk; restoring is one command. rclone gets Drive's `drive.file` permission, so it can see only
the files it created, not the rest of the account. The remote's name comes from
`GRUMBLE_ARCHIVE_REMOTE`, so no account details are in the repository.
