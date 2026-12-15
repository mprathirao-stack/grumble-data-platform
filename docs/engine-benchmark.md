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

## Spark in CI

CI's `engines` job installs Java 21 and the benchmark's packages, then runs all four queries on a
small fixture on DuckDB, Polars, Sail and Spark, and fails unless every engine gives the same
answers (`tests/test_engines.py`). It also fails if Spark was skipped, so Spark can't quietly drop
out of the check.

## Run it

    uv sync --group bench
    uv run --group bench python -m grumble.engines

It finds the lake's two newest full copies (in `data-dev/` unless `CFPB_DATA_DIR` says otherwise),
skips Spark when Java 17 or later isn't installed, and writes `bench/engines.json`. Options:
`--repeats`, `--engines duckdb,polars`, `--older` and `--newer` for other files.
