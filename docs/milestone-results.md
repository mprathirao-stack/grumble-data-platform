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
  then put on hold by choice; a failed run showed only on the
  status page. Since v0.54.0 the home page says it too, and that replaced the plan for alerts (D59).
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

## M4, enforcement and analysis (14 December 2026)

**Planned.** With the enforcement actions already read and matched (v0.11), the analysis they make
possible: complaints before each action against peers, company pages, statistics in the findings
report, fair comparisons, and an early-warning backtest. Estimated at about 6 days.

**Shipped.** v0.19.0 and v0.22.0 to v0.25.0, all on 14 December:

- Complaints before each enforcement action against size-matched peers (difference in differences).
- A page for every company named in an action, with its actions on the complaint timeline.
- An effect size, a 95% interval and its method for every comparison in the findings report.
- States per 100,000 people and the 25 largest banks per $1 billion of deposits, with two new
  public sources (FDIC deposits, Census populations) loaded by the daily run.
- An early-warning signal, backtested against past actions.

**Numbers.**

| Measure | Result |
|---|---|
| Complaints before an action, against peers | No sign of a rise: median -4% over 76 actions; mean -14% (95% interval -27% to -1%), pulled down by 5 companies whose complaints fell sharply |
| Early-warning signal (a doubling of a company's share) | Caught 5 of 185 actions, and actions followed alerts less often than the base rate, at all three thresholds |
| Tests at the end | 183 Python, 23 browser |

**Slipped, and why.**

- **The early-warning signal doesn't work.** The result is published as a failed test, with no list
  of companies (D26). A list from a signal that doesn't predict would only name companies.
- **The estimate.** About 6 days of work was done in one, alongside the first AI slice (v0.18.0 to
  v0.21.0).

## M5, BI and self-serve (14 to 15 December 2026)

**Planned.** A semantic layer, a dashboard on it, downloads and in-browser SQL. Estimated at about
4 days.

**Shipped.** v0.26.0 to v0.30.0:

- Every gold and reference table as Parquet and CSV, with its spec, on a downloads page.
- SQL in the browser on the published tables (DuckDB-WASM, loaded only on that page).
- Metrics defined once in dbt MetricFlow; the site's summary and monthly chart computed from them,
  identical to before.
- A dashboard on those metrics, with filters by year, product, state and company kept in the
  address.
- Along the way: tidier navigation, and "coming soon" badges that follow the published data.

**Numbers.**

| Measure | Result |
|---|---|
| Summary and monthly chart from the semantic layer | No published number changed on the full data |
| Dashboard data | One file of about 2.4 MB (0.65 MB compressed), by year with the smaller companies grouped |
| Tests at the end | 191 Python, 32 web unit, 45 browser |

**Slipped, and why.**

- **Evidence was dropped (D30).** The plan named Evidence for the dashboard. Its open-source
  framework is no longer maintained and its successor needs an account, so the dashboard became a
  page of the site.
- **A wrong description of the on-time rate.** The semantic layer's first description of the
  on-time flag was wrong, and was corrected in v0.30.0.

## M6, data science and ML (15 December 2026)

**Planned.** A late-response classifier with experiment tracking, a model card and daily scoring;
a volume forecast; segmentation; probabilistic name matching. Estimated at about 7 days.

**Shipped.** v0.31.0 to v0.36.0:

- A daily volume forecast on the overview, against repeating last week ([forecast](forecast.md)).
- A late-response model, tested once on later months ([late responses](late-response.md)).
- Every training run logged to MLflow, a model registry, and a model card ([model card](model-card.md)).
- Daily scoring with retraining, calibration and drift checks.
- Company-name linking with Splink ([linking company names](company-links.md)).
- Companies grouped by their complaint profile ([companies grouped](segments.md)).

**Numbers.**

| Measure | Result |
|---|---|
| Forecast error over half a year, against last week's numbers | 5.4% against 5.4%: a tie; better 1 to 7 days ahead, worse at 28 |
| Late responses, average precision against the company's recent late rate | 0.818 against 0.739 |
| Calibration, checked on a held-out month | Brier score 0.001354 to 0.001297; the top band closer, one middle band worse |
| Company-name links, cross-validated | 14 of 14 links right, 14 of 18 duplicates found |
| Company groups | 5, stability 0.96 under resampling |
| Tests at the end | 218 Python, 4 Airflow DAG, 33 web unit, 46 browser |

**Slipped, and why.**

- **First attempts lost to the baselines.** A late-response model trained on a whole year scored
  below the simple rule, and the forecast only ties repeating last week. Both results are
  published as they are.
- **Unsupervised training failed for name linking.** Splink's usual training learned nothing,
  because same-company pairs are too rare. The weights come from checked pairs instead, and those
  were checked by an AI assistant, not a person (D35).
- **A false drift alarm.** The first drift check used the training months' deciles, which fell
  exactly on the credit bureaus' values, so small changes read as drift. Fixed bins replaced them
  (D34).
- **Not yet seen in production.** Daily scoring first runs with the scheduled run on 15 December.
- **The estimate.** About 7 days of work was done in two, with every model compared with a simple
  baseline.
