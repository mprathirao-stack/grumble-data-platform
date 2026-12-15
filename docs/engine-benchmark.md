# Engine benchmark

Grumble runs on DuckDB and Polars on one machine. Many teams would reach for Spark at this size.
The benchmark asks whether they need to: it runs the same four queries on DuckDB, Polars and Sail,
on the same real data, and checks they give the same answers. Spark runs the same queries in CI,
where the answers are checked against the other engines (#33).

- **DuckDB** (MIT): SQL, in-process.
- **Polars** (MIT): a DataFrame library, its lazy API.
- **Sail** (Apache 2.0): a Rust engine that runs PySpark code unchanged. It speaks Spark's own client
  protocol (Spark Connect), so the program written for Spark runs on it with no Java.
- **Apache Spark** (Apache 2.0): the same PySpark program, in CI only (it needs Java, which this
  project doesn't install on the machine it runs on).

## The queries

On two full copies of the CFPB bulk file from the lake: 21 October 2026 (18,560,908 complaints) and
9 December 2026 (19,739,532), 163 MB and 174 MB of Parquet.

| Query | What it does | What it exercises |
|---|---|---|
| `by_product_year` | Complaints per product and year | A scan and a group-by |
| `company_on_time` | The 25 companies with the most complaints, and how many were answered on time | A conditional sum, a sort and a limit |
| `big_company_states` | Complaints per state about companies with at least 10,000 complaints | A join of the table with its own per-company totals |
| `latest_per_complaint` | Both copies stacked, the newest row of each complaint kept, counted by the company's response | A window over 38 million rows: what the warehouse does to rebuild a copy ([D40](decisions.md)) |

Each query is written once per engine family (`src/grumble/engines.py`): SQL for DuckDB, the lazy
API for Polars, and one PySpark program for both Sail and Spark.

## Results

Measured on 15 December 2026, on one machine with 20 CPU cores and 131 GB of memory, shared with
other services that held about 87 GB during the run. Each query ran 3 times on each engine, each run
in a new process. **Time** is the median of the three, the query alone: reading the files and
computing the answer, not starting the engine. **Peak memory** is the most the process ever held,
engine start included.

| Query | DuckDB 2.0.1 | Polars 2.2.0 | Sail 0.8.0 |
|---|---|---|---|
| `by_product_year` | 0.11 s · 0.1 GB | 0.15 s · 0.4 GB | 0.29 s · 0.7 GB |
| `company_on_time` | 0.10 s · 0.2 GB | 0.16 s · 0.4 GB | 0.17 s · 0.9 GB |
| `big_company_states` | 0.38 s · 1.2 GB | 0.26 s · 0.6 GB | 0.29 s · 1.0 GB |
| `latest_per_complaint` | 1.31 s · 5.5 GB | 3.10 s · 2.5 GB | 5.53 s · 4.4 GB |

Every engine's answers matched DuckDB's on every query. Starting an engine took about 0.1 s for
DuckDB and Polars, and 0.3 to 0.5 s for Sail, which starts a server inside the process. The raw
numbers, each run's time and the versions are in [`bench/engines.json`](../bench/engines.json).

**What this shows:**
- At this size one machine is enough. The heaviest query, a window over 38 million rows, took a
  median of 1.3 to 5.5 seconds on the three engines (no run over 8 seconds). There is no need for a
  cluster at this size.
- DuckDB was fastest on the heavy query. Polars used the least memory on it, about half of DuckDB's.
- Sail ran the PySpark program unchanged and gave the same answers, in about four times DuckDB's
  time on the heavy query and similar times on the others. That is the case for it: if the data
  outgrew one machine, the same PySpark code could move to a Spark cluster; until then it runs here
  without Java.
- The three short queries finish in under half a second on every engine. Differences there are
  mostly fixed costs and noise, not a ranking.

**What it doesn't show.** The machine was shared, and runs varied: the heavy query took 2.2 to 4.4 s
across Polars' three runs. Three runs are enough to see the size of the differences, not to rank
engines within 2×. The files were already in the operating system's cache after the first run, so
this measures computing, not reading from disk. Each engine ran with its default settings, except
DuckDB, which was limited to 16 GB as in the pipeline. Spark has no timings here: in CI it runs on a
different machine, so its times wouldn't be comparable.

## The history as a PySpark job

The second test (#65) is a whole pipeline step, not a single query. dbt builds the complaint
history (`gold.dim_complaint_history`, one row per version of each complaint) in DuckDB.
`src/grumble/spark_history.py` builds the same table as a PySpark job, on Sail or Spark:
1. dbt's two inputs, the changes to each complaint in each copy and the list of copies, are
   exported from the warehouse to Parquet (Spark can't read a DuckDB file);
2. the job finds where each complaint's fingerprint changes, numbers the versions, works out when
   each complaint was last seen, and writes the history as Parquet;
3. DuckDB compares the result with dbt's table both ways (`EXCEPT ALL`): every row must appear in
   both, as many times in each.

| Where | Engine | Data | Rows built | Identical to dbt's | Job time | Engine start |
|---|---|---|---|---|---|---|
| This machine | Sail 0.8.0 | The lake: 22,125,642 changes over 4 copies | 21,781,753 | Yes | 30.1 s (14.0 GB peak) | 0.34 s |
| This machine | dbt on DuckDB 2.0.1 (the model itself) | The same | 21,781,753 | (the reference) | 19.1 s (median of 15.5, 19.1, 25.4) | |
| CI | Sail 0.8.0 | The test fixture: 2 copies, 7 rows | 7 | Yes | 0.04 s | 0.39 s |
| CI | Spark 4.3.0, Java 21 | The same | 7 | Yes | 5.54 s | 4.93 s |

On the real data the PySpark job on Sail took about 1.6 times as long as dbt's SQL on DuckDB, and
gave exactly the same 21.8 million rows. The CI rows ran on the same machine, so Sail and Spark can
be compared there, but only for what they show at 7 rows: Spark's fixed cost of starting Java and
planning a job, about 10 seconds, against Sail's half second. They say nothing about either
engine's speed on real data. The dbt time is its own log's figure for the model with
`--full-refresh`; the Sail time is the job alone, without the export (6.1 s) or the check.

dbt stays the pipeline's way to build the history (D44): the job shows the same logic runs
unchanged on Spark's API, which is what a move to a cluster would need.

    uv run --group bench python -m grumble.spark_history            # Sail; --engine spark needs Java

## Spark in CI

CI's `engines` job installs Java 21 and the benchmark's packages, then runs all four queries on a
small fixture on DuckDB, Polars, Sail and Spark, and fails unless every engine gives the same
answers (`tests/test_engines.py`). It builds the fixture's history with dbt and runs the PySpark
history job on Sail and on Spark, and fails unless both match dbt's table exactly
(`tests/test_spark_history.py`); their timings go in the job's summary. It also fails if Spark was
skipped, so Spark can't quietly drop out of the check.

## Run it

    uv sync --group bench
    uv run --group bench python -m grumble.engines

It finds the lake's two newest full copies (in `data-dev/` unless `CFPB_DATA_DIR` says otherwise),
skips Spark when Java 17 or later isn't installed, and writes `bench/engines.json`. Options:
`--repeats`, `--engines duckdb,polars`, `--older` and `--newer` for other files.
