# Operations

How Grumble runs every day, what it promises, and what to do when a run fails.
The public view of all this is the [status page](https://grumble.mprathi.com/status).

## The daily run

Airflow 3.4 runs the DAG `grumble_daily` ([orchestration/dags/grumble_daily.py](../orchestration/dags/grumble_daily.py))
at 11:30 UTC on an always-on machine. Airflow only schedules and retries: every step is a plain
`grumble <step>` command, so any of them can be run by hand the same way.

| Step | Command | What it does | Retries |
|---|---|---|---|
| preflight | `grumble preflight` | Moves the run's checkout to the newest release, then checks there are 15 GB free | 1 |
| fetch | `grumble fetch --every-days 1` | Downloads the bulk file if the CFPB published a new one since the last copy | 2 |
| bronze | `grumble bronze` | Lands a new copy as Parquet and commits it to the Iceberg table | 1 |
| api | `grumble api` | Pulls the last 30 days from the CFPB API (dlt) | 2 |
| check | `grumble check` | Keeps today's bulk file as one Parquet file, only to check the API against; the zip is deleted | 2 |
| enforcement | `grumble enforcement --every-days 7` | Fetches the CFPB's enforcement actions if a weekly copy is due (one page every 1.5 seconds), then loads the newest copy | 2 |
| build | `grumble build` | `dbt build`: every model and every data test; then the dbt docs | 0 |
| publish | `grumble publish --out web/.data-next` | The site's data files, validated against the contract, into a staging folder; the forecast's training run is logged to MLflow in `models/` | 1 |
| report | `grumble report --out web/.data-next` | The findings report, into the same staging folder | 1 |
| promote | `grumble promote web/.data-next` | Swaps the staging folder in as the site's data, all at once | 1 |
| status | `grumble status --run-id …` | Writes the status page's data: always runs, even after a failure | 0 |
| incident | `grumble incident --run-id …` | After a failed run only: a local model drafts the likely cause for the status page, each claim citing the log lines it came from ([incident drafts](incidents.md)); the draft then waits on the [approval desk](approval-desk.md) for a person to check; skipped when no model answers, never fails the run | 0 |
| review | `grumble review` | Once a week is over: a local model writes its review from facts worked out by code, held back if a number doesn't match ([weekly review](weekly-review.md)); waits for the next run when no model answers, never fails the run | 0 |
| deploy | the deploy command | Deploys the site's data (portfolio-ship's `ship-data`) | 1 |
| brief | `grumble brief` | A private list of what needs attention, kept in the data folder and shown on the approval desk ([morning brief](morning-brief.md)). `deployed`, beside it, has no command: it fails the run when the deploy failed, which a good brief would otherwise hide | 0 |
| score | `grumble score` | Scores the last 30 days of complaints for late-response risk and checks the inputs for drift; trains a new model version first when one is due. Stays in the data folder | 0 |
| summaries | `grumble summaries` | Writes a summary for each company page whose facts changed (about monthly) with a local model, keeping only those whose every number is a fact; skipped when no model answers. The next publish shows them | 0 |
| drive | `grumble drive --keep 8` | Optional: copies downloaded zips to the Google Drive cold archive, keeps the newest 8 | 2 |
| prune | `grumble prune --keep N` | Optional: deletes downloaded zips already landed in bronze, once the archive step passed or is off | 1 |

**A failed step stops the data.** The steps after it don't run, nothing is promoted, and the live
site keeps yesterday's data. `status`, `incident`, `review` and `deploy` still run, so the status page shows
the failure (which step, and its error's last line with local folders removed) and a draft of its
likely cause.

**Only released code runs.** The run works in its own checkout, moved to the newest release tag
before each run, and the deploy refuses a checkout that isn't exactly at it. Code reaches the
schedule only through a reviewed pull request and a release; data reaches the site only after every
dbt test has passed.

**Dev and production data are separate.** The scheduled run keeps its data in its own folder, named
by `CFPB_DATA_DIR` in the service's settings. Local commands default to `data-dev/`, so a dev build
never locks or changes the data the site is published from. To work on real data, fill dev from
production:

```sh
uv run grumble dev-copy --from <production data folder>          # add --replace to start dev over
```

It copies the warehouse while holding production's file open read-only, so it stops with "in use"
if a run is writing (avoid 11:30 UTC, when the daily run starts; a dev-copy holding the file then
would fail the run's build). Bronze files are hard-linked rather than copied, since a landed file is
never rewritten. The lake is not copied: its catalog records absolute paths, so dev registers the
same bronze files in a lake of its own and can never write into production's. Nothing in
production is written.

**Daily copies, stored as their changes (#32).** Each full copy of the bulk file is a 340 MB to
1.6 GB zip and 140 to 175 MB of bronze Parquet. Until December 2026 the lake kept a full copy weekly,
and the warehouse kept every complaint in every copy (`stg_complaint_versions`, 67.7 million rows
at four copies, most of a 4.9 GB warehouse): a daily copy would have filled the disk within weeks.
Now the bronze step stores each copy after the first as a **change file**: the complaints that are
new or differ in any column from the copy before, and one row for each complaint removed
([bronze.py](../src/grumble/ingest/bronze.py)). Before a change file is kept, the copy is rebuilt
from it and compared with the downloaded file, column by column; a mismatch stops the step. The
warehouse reads the changes too (`stg_complaint_changes`, one row per change), and the macro
`silver.complaints_as_of(day)` rebuilds any copy. Measured on the real data (decision
[D40](decisions.md)):

| | Full copy | As changes |
|---|---|---|
| Dec 14 copy against Dec 9 (5 days) | 175 MB, 19,852,861 complaints | 1.7 MB: 128,865 added, 67,049 changed, 15,536 removed |
| Dec 9 copy against Oct 21 (7 weeks) | 174 MB, 19,739,532 complaints | 13.3 MB: 1,233,722 added, 544,212 changed, 55,098 removed |
| Warehouse at four copies, built fresh | 4.9 GB (67.7 million rows of versions) | 1.5 GB (22.1 million rows of changes) |

So a daily copy adds about a third of a megabyte to bronze instead of 175 MB. The four copies
stored before this change stay as full copies: rewriting them would save about 480 MB, but would
also break the lake's time travel to those commits. The site's lake table shows how each copy is
stored and its size on disk. A copy older than one already stored as changes can't be added any
more (the later change files were made against the copies before them), so `grumble bronze --all`
backfills only into a lake of full copies. Landing a copy takes about 30 seconds, within the same
16 GB memory cap as dbt (`GRUMBLE_DUCKDB_MEMORY`).

**Why a same-day check copy.** The API pull is checked against the bulk file complaint by complaint.
Against an older copy, every complaint published since and every response changed since would count
as a difference. So `check` keeps today's file whole as one Parquet file in `data/check/` (about
170 MB, replacing yesterday's, never added to the lake or the history): written out from the lake
when the lake has that day's copy, otherwise downloaded, with the zip deleted. The reconciliation compares it with what the
newest API pull returned, over the days that pull covers in full.

**The headline numbers and the history are both daily.** The current state of every complaint
(`stg_complaints`, and from it the headline numbers, the per-day chart, the monthly totals and the
company table) is the lake's newest copy, or the same-day copy when that is newer (on a day the
lake took no copy), so the site names that day's file. The data test `same_day_copy_not_shrunk`
fails the build if the same-day copy has more than 1% fewer complaints than the lake's newest
copy, the same rule as the bronze step.

**Downloaded zips are deleted** once they are in bronze, keeping the newest two
(`GRUMBLE_PRUNE_KEEP=2`): bronze keeps every row and column of the file, as text, and the manifest
of each download (its size and SHA-256) stays.

**Cold archive.** Before that, `drive` copies each downloaded zip to a Google Drive folder, checks
it against the local file's MD5, and keeps the newest eight copies there (about 3 GB). It signs in
with the machine's own Google credentials, limited to the files it created
([D10](decisions.md#d10-cold-archive-of-raw-files-on-google-drive-least-privilege-2026-12-09-accepted-2026-12-10)).
If it fails, nothing is deleted locally and the run is marked failed in Airflow; the public status
page reports on the site's data only. To set it up on a new machine:
`gcloud auth application-default login --scopes=openid,https://www.googleapis.com/auth/userinfo.email,https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/drive.file`,
then `gcloud auth application-default set-quota-project <a project with the Drive API on>`, then
set `GRUMBLE_DRIVE_FOLDER`.

### Restore drill

An archive is only worth having if a file comes back from it. `grumble restore-drill <snapshot
date>` brings one archived zip back from Drive into a scratch folder, checks it twice (Drive's MD5
proves the transfer; the SHA-256 in the original download's manifest proves it is the file the
CFPB published), rebuilds bronze from it with the daily run's own code, compares the result with
the lake's bronze file column by column (only the load time may differ), then deletes the scratch
folder. It writes nothing outside that folder. Run it against the dev folder (`data-dev/`, which
shares production's bronze files) so production is not touched.

| Drill | Copy restored | Size | Download | Checksums | Rebuild bronze | Compare | Result |
|---|---|---|---|---|---|---|---|
| 14 Dec 2026 | 2026-10-21 | 357 MB | 5 s | 1 s | 15 s (18,560,908 rows) | 1 s | Identical to the lake |

So a lost local copy costs about half a minute per file to bring back. To put a restored file
back for real (to rebuild bronze after losing it), download it from the archive folder into
`data/raw/bulk/<snapshot date>/` next to its manifest and run `grumble bronze --all`. Run the drill
again after any change to the archive or bronze code, and add a row here.

### Recreate the hosting

The hosting is code too. [web/cloudflare.config.ts](../web/cloudflare.config.ts) declares the
Worker (its name, runtime settings and logging) and its address; a deploy with `cf` creates or
updates all of it, including the custom domain and its DNS record. Nothing about the site was set
up by hand in Cloudflare's dashboard. To rebuild it in an empty account that holds the domain's
zone: sign in with `cf`, then `cd web && bun install && bun run deploy`. The site's data comes
from the pipeline (`grumble publish` writes it into `web/public/data/` before a deploy).

The answers to "Was this page useful?" are in a D1 database named `grumble-feedback`. In a new account, create
it and its table before the first deploy: `bunx cf d1 create --name grumble-feedback`, then `bunx cf d1
migrations apply <its id>`. Until then the form says that answers can't be saved, and the rest of the site
works. The drill copy has no database.

`bun run recreate-drill` proves this without touching the live site. With `GRUMBLE_DRILL=1` the
same config describes a copy named `grumble-drill` on a workers.dev address instead of the
domain; the drill deploys it, checks that the pages and both data files answer, and deletes it.

| Drill | Deploy | Pages and data answering | In all | Result |
|---|---|---|---|---|
| 14 Dec 2026 | 14 s | 15 s later (`/`, `/status`, `site.json`, `status.json`) | 29 s | Served the site's data (19,739,532 complaints); deleted after |

This replaces OpenTofu, which the roadmap first planned. The config file already describes
everything the site uses, and a second tool managing the same Worker and domain would drift from
it. OpenTofu becomes worth adding if the project needs resources `cf` does not manage.

## What a run costs

Every step logs its seconds, the bytes it read from and wrote to disk (counted by the operating
system for the step and the processes it started, such as dbt; reads served from memory are not
counted), and the data folder's size afterwards. The [status page](https://grumble.mprathi.com/status)
charts each run's minutes by part (API pull, dbt build, other steps) and lists the disk numbers. Runs
before 15 December 2026 have times only.

Where the time goes, from the runs of 11 to 14 December 2026: the API pull takes 6 to 18 minutes
(about 80 pages of 10,000 complaints, mostly waiting for the CFPB's servers, with a one-second pause
between pages), the dbt build 1 to 2 minutes, everything else under a minute.

**One optimisation, measured.** Two models, `agg_snapshot_changes` and `dim_complaint_history`, read
every row of every stored copy (67.7 million rows at four copies) and took most of the build. Their
input only changes when a new copy arrives, so they now keep their table when the copies they
cover and their own SQL are unchanged (since #32 they read the changes, 22.1 million rows, and
`stg_complaint_changes` is reused the same way) (each stores a checksum of its SQL, so a code change always
rebuilds it; [macros/reuse_history.sql](../transform/macros/reuse_history.sql)). On the real data, on
a day with no new copy (dev folder, 14 December 2026):

| | Before | After |
|---|---|---|
| Build step | 102 s | 11 s |
| `agg_snapshot_changes` / `dim_complaint_history` | 79 s / 91 s | 1.2 s / 2.9 s |
| Read from disk | 17.2 GB | 1.1 GB |
| Written to disk | 33.2 GB | 1.5 GB |

All 77 data tests pass either way, and a test checks that the reused tables equal rebuilt ones. On a
weekly-copy day both are rebuilt, as before.

## Service-level objectives

| Objective | Target | Measured from |
|---|---|---|
| **Fresh data** | the site's data comes from a run that finished within the last 30 hours | the newest successful run |
| **Runs that succeed** | at least 95% of runs over 30 days | every run in the window |

Thirty hours is a daily run plus slack for one retry or a late start; 95% allows one failed run a
month. Both are computed by `grumble status` from the run history (`data/runs/history.jsonl`) and
shown on the status page, met or not.

## Settings

All in the Airflow service's environment file on the machine, never in the repo:

| Variable | Meaning |
|---|---|
| `CFPB_DATA_DIR` | production's data folder: raw files, lake, warehouse, run logs (local commands default to `data-dev/`) |
| `GRUMBLE_UPDATE_CHECKOUT=1` | move the run's checkout to the newest release before each run |
| `GRUMBLE_DEPLOY_COMMAND` | the deploy command; unset, the deploy step is skipped |
| `GRUMBLE_DRIVE_FOLDER` | the Google Drive folder for the cold archive; unset, the archive step is skipped |
| `GRUMBLE_DRIVE_KEEP` | archived copies to keep on Drive (default 8) |
| `GRUMBLE_PRUNE_KEEP` | delete downloaded zips already in bronze, keeping the newest N; unset, keep all |
| `GRUMBLE_BULK_EVERY_DAYS` | days between copies of the bulk file (default 1; each stored as its changes) |
| `GRUMBLE_BULK_GRACE_DAYS` | how long runs go on while the CFPB's bulk file is missing (default 7) |
| `GRUMBLE_ENFORCEMENT_EVERY_DAYS` | days between copies of the enforcement actions (default 7) |
| `GRUMBLE_DUCKDB_MEMORY` | DuckDB's memory limit for dbt (default 16GB) |

## When a run fails

1. Read the status page or the Airflow UI (served on the machine's private network only) for the
   failed step and its error. The status page may have a draft of the likely cause under it: check
   its cited lines before trusting it.
2. Fix the cause. A data test that fails is the pipeline working: find out whether the source changed
   or the code is wrong, and change one of them through a pull request.
3. Rerun: clear the failed task in Airflow (it reruns that step and everything after it), or run
   the steps by hand in the checkout with `GRUMBLE_RUN_ID` set to the same run, then `grumble status`.
   Running a step or a whole day again is safe: a test runs the same day twice on the sample data and
   checks that every warehouse table and published file comes out the same; only the run's own times
   differ.
4. If it affected the public site or took more than a day to fix, write a postmortem below.

### When the row-count check fails

The bronze step refuses a new copy of the bulk file that has more than 1% fewer complaints than
the copy before it, and the run fails at that step with the two counts. Until now the count has only
grown between copies; the most removed between two copies was 90,028 of 12.3 million (0.7%), with
far more added. A bigger drop most likely means a cut-off or partial file. Nothing reaches bronze,
the lake or the site, which keeps the last good data.

1. Look at the downloaded zip in `data/raw/bulk/<date>/`: its size against the last one, and
   whether it opens.
2. If the file is broken, delete that folder. The next run downloads the file again if the CFPB has
   published a new one.
3. If the CFPB really removed that many complaints (check its site for a notice), land it by hand
   with `grumble bronze --max-drop <share>`, then rerun the rest of the day's steps, and write down
   why in a postmortem. The data test `bulk_copy_not_shrunk` then warns on the status page, so the
   drop stays visible.

### When the CFPB bulk file is missing

On 15 December 2026 the CFPB's bulk file answered 404 for a few hours. The scheduled run failed,
even though the CFPB's page still linked the file. It answered again by 14:30 UTC, with a new copy
dated that morning. Since then (D42), when the file answers 404, 410, 429 or a server error, or
doesn't answer at all, `fetch` and `check` print a warning and let the run go on:
- the lake keeps its newest copy, and the check copy stays the last one downloaded;
- the API step still brings in each day's new complaints;
- the status page says since when the file has been missing, and until when runs will go on.

The outage is recorded in `data/runs/bulk_outage.json` and removed the first time the file answers.
If it is still missing after `GRUMBLE_BULK_GRACE_DAYS` (7), `fetch` and `check` fail again. Then:
1. Check the [CFPB's data page](https://www.consumerfinance.gov/data-research/consumer-complaints/)
   for a new link or a notice.
2. If the file moved, change `BULK_URL` in `src/grumble/ingest/bulk.py` through a pull request.
3. If it is gone for good, raise the grace period while deciding what the site should say: the
   complaint histories stop at the last copy.

A 403 still fails the run at once: that means the CFPB refused this machine, which is ours to fix.

## Postmortems

Blameless, short: what happened, the impact, the cause, what fixed it, what changes.

- [2026-12-10: the warehouse build was killed for running out of memory](postmortems/2026-12-10-warehouse-build-killed.md)
- [2026-12-10: the cross-check showed 46,000 false differences after the first scheduled run](postmortems/2026-12-10-cross-check-false-differences.md)
