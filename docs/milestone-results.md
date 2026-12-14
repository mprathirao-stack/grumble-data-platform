# Milestone results

Each milestone starts with a goal in the [roadmap](roadmap.md). This page records, once a
milestone is finished, what was planned, what shipped, what the numbers show, and what slipped and
why. Numbers come from the release notes, the run history on the
[status page](https://grumble.mprathi.com/status) and the [operations guide](operations.md).

## M1, the thin slice (9 December 2026)

**Planned.** Download the CFPB file, land it as bronze, build a tested dbt warehouse, publish
small files and a website with the latest days, fifteen years of trends and the pipeline's own
run.

**Shipped.** All of it, as v0.1.0, and a fix the same day (v0.1.1).

**Numbers.** 19.7 million complaints landed as bronze Parquet; a star schema of 2 seeds and 6
models with 21 data tests; a typed contract on every published file. 10 Python tests, 7 web unit
tests and 7 browser tests at the end.

**Slipped, and why.** The charts and pipeline panel stayed invisible on the live site
([#19](https://github.com/mprathirao-stack/grumble-data-platform/issues/19)): the scroll animation
ran before the data had loaded. They now fade in when scrolled to, and a browser test covers it.
Its two GitHub issues
were opened afterwards, on 10 December, to record the work.

## M2, history and incremental loads (10 December 2026)

**Planned.** Backfilled copies and a type 2 history of every complaint, a daily API pull with
dlt, Iceberg tables with time travel, hosted dbt docs, a first findings report and a cold
archive for raw files.

**Shipped.** v0.2.0 to v0.5.0:

- Three earlier bulk files backfilled from the Internet Archive, and a type 2 history built from
  the stored copies.
- The API pull, reconciled complaint by complaint against the bulk file.
- Bronze as an Iceberg table; the warehouse can be rebuilt from any of its commits.
- Hosted dbt docs with a data dictionary, and a findings report with six findings.

**Numbers.** From December 2025 to December 2026, 744,811 complaints changed after publication,
11,423 changed company name and 90,113 were removed. All 624,255 complaints received from 10
November to 8 December 2026 matched between the API and the file on date and response. Four
copies, 67,731,745 rows, registered in the lake in under a second; a rebuild through Iceberg gave
identical results. 30 Python tests, 61 dbt tests and 11 browser tests at the end.

**Slipped, and why.** The cold archive moved to M3, where it fitted with the rest of running the
pipeline as a service (v0.7.0). The warehouse build was killed for lack of memory before v0.5.0
([postmortem](postmortems/2026-12-10-warehouse-build-killed.md)): DuckDB assumed it had most of the
machine to itself. The build now has a fixed memory limit. Two bugs reached the live site and were
fixed the same day: unreadable snapshot cards (#21), and a pipeline panel showing no tests passing
because the docs step overwrote the build's results (#23).

## M3, operations (10 to 14 December 2026)

**Planned.** Run Grumble like a service: a daily Airflow run from released code, objectives and a
status page, postmortems, a cold archive and specs for the published tables. Added while the
milestone ran: a row-count check, a rerun test, separate dev and production data, a restore drill,
cost per run, alerts, and the hosting as code (planned for M5 at first). On 10 December the
remaining work was estimated at about three days.

**Shipped.** v0.6.0 to v0.17.0, done on 14 December except alerts:

- A daily Airflow run of released code only; new site data is built aside and swapped in whole.
- A status page with two objectives: data fresh within 30 hours, and 95% of runs succeeding.
- Two postmortems; specs for the 11 tables the site and report read.
- A Drive archive of the raw files (the newest 8 kept), with a restore drill.
- A row-count check that refuses a bulk copy over 1% smaller than the last one.
- A test that running the same day twice gives the same result.
- Dev and production data folders.
- Headline numbers from each day's file, time and disk per run, and a drill that recreates the
  hosting.

**Numbers.**

| Measure | Result |
|---|---|
| Runs that succeeded | 8 of 8 recorded runs, 10 to 14 December (objective: 95%) |
| Fresh data | Met: the last good run finished on 14 December (objective: within 30 hours) |
| Time per run | 4 to 20 minutes, mostly the API pull |
| Build after the reuse change | 102 s to 11 s on a day without a new copy |
| Restore drill (one archived file back and checked) | 21 s, identical to the lake |
| Recreate drill (the hosting rebuilt under another name) | 29 s |
| Tests at the end | 125 Python, 4 Airflow DAG, 77 dbt, 14 web unit, 18 browser |

**Slipped, and why.**

- **Alerts ([#47](https://github.com/mprathirao-stack/grumble-data-platform/issues/47)).** Built,
  then put on hold by choice; the work is kept on a branch. Until then, a failed run shows on the
  status page.
- **The engine benchmark.** In the first plan for M3, it moved to M8
  ([#33](https://github.com/mprathirao-stack/grumble-data-platform/issues/33)), with the other
  work on running at larger scale.
- **A stale headline.** From 9 to 14 December the site's headline numbers came from the weekly
  copy, so the site looked stuck on 9 December although runs succeeded every day. Nothing checked
  what date a visitor sees. Fixed in v0.15.0 and v0.16.2: the headline uses each day's file, and
  the page says when the next weekly copy is due.
- **Two incidents, both fixed the same day.** The first scheduled run showed 46,000 false
  differences in the API cross-check ([postmortem](postmortems/2026-12-10-cross-check-false-differences.md)).
  And v0.16.0 broke the status page until the next run, because the page required fields the
  previous run hadn't written; v0.16.1 made the page read older files.
- **The estimate.** About three days was close: the work set out on 10 December finished on 14
  December, plus the stale-headline fix that nobody had planned.
