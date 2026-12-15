"""Engine benchmark (#33): the same four queries on DuckDB, Polars, Sail and Spark.

The input is two full copies of the CFPB bulk file from the lake (about 19 million complaints each).
Each query is written once per engine family: SQL for DuckDB, the lazy API for Polars, and PySpark's
DataFrame API for both Sail and Spark. Sail runs the PySpark code unchanged: it is a Rust engine
that speaks Spark's own client protocol (Spark Connect), with no Java.

1. `by_product_year`: complaints per product and year (a scan and a group-by).
2. `company_on_time`: the 25 companies with the most complaints and how many were answered on time
   (a group-by with a conditional sum, then a sort and a limit).
3. `big_company_states`: complaints per state about companies with at least 10,000 complaints (a
   join of the table with its own per-company totals).
4. `latest_per_complaint`: both copies stacked, the newest row of each complaint kept, counted by
   the company's response (what the warehouse does to rebuild a copy, D40; a window function).

Each run is its own process, so no engine benefits from another's cache: it starts the engine,
reads the files and runs one query, and the parent samples the memory of its whole process tree.
Every engine's results are compared with DuckDB's before any timing is kept.

    uv run --group bench python -m grumble.engines            # Spark is skipped without Java 17+
    uv run --group bench python -m grumble.engines --repeats 1 --engines duckdb,polars

Spark needs Java, which this project's machine doesn't have; CI runs the same queries on Spark
against the test fixture and checks they agree (tests/test_engines.py). Method and results:
docs/engine-benchmark.md.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

QUERIES = ("by_product_year", "company_on_time", "big_company_states", "latest_per_complaint")
ENGINES = ("duckdb", "polars", "sail", "spark")
# complaints, for big_company_states (the tests set a small one: the fixture's companies are small)
BIG_COMPANY = int(os.environ.get("GRUMBLE_BENCH_BIG_COMPANY", "10000"))
TOP = 25
DUCKDB_MEMORY = "16GB"  # as the pipeline's dbt runs (GRUMBLE_DUCKDB_MEMORY): a shared machine

Rows = list[tuple[Any, ...]]


def ordered(rows: Rows) -> Rows:
    """Rows in one order whatever the engine returned (None sorts first)."""
    return sorted((tuple(r) for r in rows), key=lambda r: [(v is not None, v) for v in r])


# ---------------------------------------------------------------------------------------------
# DuckDB: SQL

DUCKDB_SQL = {
    "by_product_year": """
        SELECT product, substr(date_received, 1, 4) AS year, count(*) AS n
        FROM read_parquet($newer, hive_partitioning = false) GROUP BY ALL""",
    "company_on_time": f"""
        SELECT company, count(*) AS n, count(*) FILTER (WHERE timely_response = 'Yes') AS on_time
        FROM read_parquet($newer, hive_partitioning = false)
        GROUP BY company ORDER BY n DESC, company LIMIT {TOP}""",
    "big_company_states": """
        WITH c AS (SELECT * FROM read_parquet($newer, hive_partitioning = false)),
        totals AS (SELECT company, count(*) AS total FROM c GROUP BY company)
        SELECT c.state, count(*) AS n
        FROM c JOIN totals USING (company) WHERE totals.total >= $big GROUP BY c.state""",
    "latest_per_complaint": """
        WITH both_copies AS (
            SELECT complaint_id, company_response_to_consumer, 1 AS copy
            FROM read_parquet($older, hive_partitioning = false)
            UNION ALL
            SELECT complaint_id, company_response_to_consumer, 2 AS copy
            FROM read_parquet($newer, hive_partitioning = false)
        ),
        latest AS (
            SELECT * FROM both_copies
            QUALIFY row_number() OVER (PARTITION BY complaint_id ORDER BY copy DESC) = 1
        )
        SELECT company_response_to_consumer, count(*) AS n FROM latest GROUP BY ALL""",
}


def duckdb_engine() -> Callable[[str, str, str], Rows]:
    import duckdb

    con = duckdb.connect()
    # nosec: DUCKDB_MEMORY is a constant in this file, and SET takes no bound parameters
    con.execute(f"SET memory_limit = '{DUCKDB_MEMORY}'")

    def run(query: str, older: str, newer: str) -> Rows:
        # nosec: the SQL is one of the fixed strings above; the paths are bound parameters
        sql = DUCKDB_SQL[query]
        params = {"newer": newer} | {
            name: value
            for name, value in (("older", older), ("big", BIG_COMPANY))
            if f"${name}" in sql
        }
        return con.execute(sql, params).fetchall()

    return run


# ---------------------------------------------------------------------------------------------
# Polars: the lazy API


def polars_engine() -> Callable[[str, str, str], Rows]:
    import polars as pl

    def run(query: str, older: str, newer: str) -> Rows:
        c = pl.scan_parquet(newer, hive_partitioning=False)
        if query == "by_product_year":
            out = c.group_by("product", pl.col("date_received").str.slice(0, 4).alias("year")).len()
        elif query == "company_on_time":
            out = (
                c.group_by("company")
                .agg(pl.len().alias("n"), (pl.col("timely_response") == "Yes").sum().alias("ot"))
                .sort(["n", "company"], descending=[True, False], nulls_last=False)
                .head(TOP)
            )
        elif query == "big_company_states":
            totals = c.group_by("company").agg(pl.len().alias("total"))
            out = (
                c.join(totals, on="company")
                .filter(pl.col("total") >= BIG_COMPANY)
                .group_by("state")
                .len()
            )
        else:
            cols = ["complaint_id", "company_response_to_consumer"]
            both = pl.concat(
                [
                    pl.scan_parquet(older, hive_partitioning=False)
                    .select(cols)
                    .with_columns(copy=pl.lit(1)),
                    c.select(cols).with_columns(copy=pl.lit(2)),
                ]
            )
            out = (
                both.filter(pl.col("copy") == pl.col("copy").max().over("complaint_id"))
                .group_by("company_response_to_consumer")
                .len()
            )
        return out.collect().rows()

    return run


# ---------------------------------------------------------------------------------------------
# PySpark: one DataFrame program for Sail and Spark


def pyspark_query(spark: Any, query: str, older: str, newer: str) -> Rows:
    from pyspark.sql import Window
    from pyspark.sql import functions as F

    c = spark.read.parquet(newer)
    if query == "by_product_year":
        out = c.groupBy("product", F.substring("date_received", 1, 4).alias("year")).count()
    elif query == "company_on_time":
        out = (
            c.groupBy("company")
            .agg(
                F.count(F.lit(1)).alias("n"),
                F.sum(F.when(F.col("timely_response") == "Yes", 1).otherwise(0)).alias("on_time"),
            )
            .orderBy(F.col("n").desc(), F.col("company").asc_nulls_first())
            .limit(TOP)
        )
    elif query == "big_company_states":
        totals = c.groupBy("company").agg(F.count(F.lit(1)).alias("total"))
        out = (
            c.join(totals, on="company")
            .where(F.col("total") >= BIG_COMPANY)
            .groupBy("state")
            .count()
        )
    else:
        cols = ["complaint_id", "company_response_to_consumer"]
        both = (
            spark.read.parquet(older)
            .select(*cols)
            .withColumn("copy", F.lit(1))
            .unionByName(c.select(*cols).withColumn("copy", F.lit(2)))
        )
        newest = Window.partitionBy("complaint_id").orderBy(F.col("copy").desc())
        out = (
            both.withColumn("rank", F.row_number().over(newest))
            .where(F.col("rank") == 1)
            .groupBy("company_response_to_consumer")
            .count()
        )
    return [tuple(row) for row in out.collect()]


def spark_session(engine: str) -> tuple[Any, Callable[[], None]]:
    """A PySpark session on Sail (a server in this process, reached by Spark Connect) or on a
    local Spark (needs Java 17+), and how to stop it. One per process: after speaking to Sail, a
    process can't start a local Spark session."""
    from pyspark.sql import SparkSession

    if engine == "sail":
        from pysail.spark import SparkConnectServer

        server = SparkConnectServer(ip="127.0.0.1", port=0)
        server.start()
        address = server.listening_address
        if address is None:
            raise RuntimeError("the Sail server did not start")
        _, port = address
        sail = SparkSession.builder.remote(f"sc://127.0.0.1:{port}").getOrCreate()

        def stop() -> None:
            sail.stop()
            server.stop()

        return sail, stop
    if engine == "spark":
        spark = (
            SparkSession.builder.master("local[*]")
            .appName("grumble")
            .config("spark.ui.enabled", "false")
            .config("spark.driver.memory", os.environ.get("GRUMBLE_SPARK_MEMORY", "16g"))
            .config("spark.sql.shuffle.partitions", str(os.cpu_count() or 8))
            .config("spark.sql.session.timeZone", "UTC")
            .getOrCreate()
        )
        spark.sparkContext.setLogLevel("ERROR")
        return spark, spark.stop
    raise ValueError(f"{engine!r} is not a PySpark engine")


def start(engine: str) -> tuple[Callable[[str, str, str], Rows], Callable[[], None]]:
    """Start an engine: its query function and how to stop it."""
    if engine == "duckdb":
        return duckdb_engine(), lambda: None
    if engine == "polars":
        return polars_engine(), lambda: None
    if engine in ("sail", "spark"):
        session, stop = spark_session(engine)
        return (lambda q, o, n: pyspark_query(session, q, o, n)), stop
    raise ValueError(f"no engine {engine!r}")


def java_major() -> int | None:
    """The major version of the Java on PATH or in JAVA_HOME, if any (Spark needs 17 or later)."""
    home = os.environ.get("JAVA_HOME")
    java = str(Path(home) / "bin" / "java") if home else shutil.which("java")
    if not java:
        return None
    try:
        text = subprocess.run([java, "-version"], capture_output=True, text=True).stderr
    except OSError:
        return None
    version = text.split('"')[1] if '"' in text else ""
    first = version.split(".")[0]
    major = version.split(".")[1] if first == "1" else first  # "1.8.0" is Java 8
    return int(major) if major.isdigit() else None


# ---------------------------------------------------------------------------------------------
# Measuring: one process per run, its peak memory as the kernel recorded it


def measure(engine: str, query: str, older: str, newer: str) -> dict[str, Any]:
    """Run one query on one engine in a new process; its timings, peak memory and result.

    The peak is the most resident memory the process ever held (the kernel's maxrss, Linux: in
    KiB). Sail, DuckDB and Polars run inside that process. For Spark it is the larger of the
    Python process and the Java one it starts (CI only)."""
    child = subprocess.Popen(
        [sys.executable, "-m", "grumble.engines", "--one", engine, query, older, newer],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    out = child.stdout.read() if child.stdout else ""
    _, status, usage = os.wait4(child.pid, 0)
    if os.waitstatus_to_exitcode(status) != 0:
        raise RuntimeError(f"{engine} {query} exited with {os.waitstatus_to_exitcode(status)}")
    found = json.loads(out.strip().splitlines()[-1])
    peak = max(usage.ru_maxrss * 1024, found.pop("children_peak_bytes"))
    return {**found, "peak_bytes": peak}


def one(engine: str, query: str, older: str, newer: str) -> None:
    """The child's side: start the engine, run the query once, print one line of JSON."""
    t0 = time.perf_counter()
    run, stop = start(engine)
    t1 = time.perf_counter()
    rows = ordered(run(query, older, newer))
    t2 = time.perf_counter()
    stop()
    import resource

    children = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss * 1024  # Spark's Java
    print(
        json.dumps(
            {
                "startup_s": t1 - t0,
                "query_s": t2 - t1,
                "rows": rows,
                "children_peak_bytes": children,
            },
            default=str,
        )
    )


def benchmark(
    older: Path, newer: Path, engines: list[str], repeats: int, out: Path
) -> dict[str, Any]:
    """Every query on every engine, `repeats` times each; results checked against DuckDB's."""
    results: list[dict[str, Any]] = []
    for query in QUERIES:
        expected: Rows | None = None
        for engine in engines:
            runs = [measure(engine, query, str(older), str(newer)) for _ in range(repeats)]
            rows = [tuple(r) for r in runs[0]["rows"]]
            if expected is None:
                expected = rows
            agrees = rows == expected
            results.append(
                {
                    "query": query,
                    "engine": engine,
                    "query_s": round(statistics.median(r["query_s"] for r in runs), 2),
                    "startup_s": round(statistics.median(r["startup_s"] for r in runs), 2),
                    "peak_gb": round(max(r["peak_bytes"] for r in runs) / 1e9, 2),
                    "runs": [round(r["query_s"], 2) for r in runs],
                    "result_rows": len(rows),
                    "agrees_with_first_engine": agrees,
                }
            )
            print(
                f"{query:22} {engine:7} {results[-1]['query_s']:7.2f} s"
                f"  peak {results[-1]['peak_gb']:5.1f} GB" + ("" if agrees else "  RESULTS DIFFER"),
                flush=True,
            )
    report = {
        "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "machine": {"cpus": os.cpu_count(), "memory_gb": round(memory_bytes() / 1e9)},
        "inputs": {
            "older": {"copy": copy_day(older), "complaints": parquet_rows(older)},
            "newer": {"copy": copy_day(newer), "complaints": parquet_rows(newer)},
        },
        "engines": engines,
        "versions": versions(engines),
        "repeats": repeats,
        "duckdb_memory_limit": DUCKDB_MEMORY,
        "results": results,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1) + "\n")
    return report


def memory_bytes() -> int:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemTotal:"):
            return int(line.split()[1]) * 1024
    return 0


def copy_day(path: Path) -> str:
    return path.parent.name.removeprefix("snapshot_date=")


def parquet_rows(path: Path) -> int:
    import duckdb

    with duckdb.connect() as con:
        found = con.execute("SELECT count(*) FROM read_parquet(?)", [str(path)]).fetchone()
    return int(found[0]) if found else 0


def versions(engines: list[str]) -> dict[str, str]:
    from importlib.metadata import version

    packages = {"duckdb": "duckdb", "polars": "polars", "sail": "pysail", "spark": "pyspark"}
    return {e: version(packages[e]) for e in engines}


def full_copies(bronze_dir: Path) -> list[Path]:
    """The lake's copies stored in full, oldest first."""
    from grumble.ingest import bronze

    return [c.path for c in bronze.copies(bronze_dir) if not c.changes]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grumble.engines", description=__doc__.split("\n")[0])
    parser.add_argument("--one", nargs=4, metavar=("ENGINE", "QUERY", "OLDER", "NEWER"))
    parser.add_argument("--engines", default=",".join(ENGINES))
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--older", type=Path, help="default: the lake's second-newest full copy")
    parser.add_argument("--newer", type=Path, help="default: the lake's newest full copy")
    parser.add_argument("--out", type=Path, default=Path("bench") / "engines.json")
    args = parser.parse_args(argv)
    if args.one:
        one(*args.one)
        return 0
    from grumble import paths

    copies = full_copies(paths.BRONZE)
    older = args.older or copies[-2]
    newer = args.newer or copies[-1]
    engines = args.engines.split(",")
    if "spark" in engines and (java_major() or 0) < 17:
        print("spark: skipped, it needs Java 17 or later (CI runs it: tests/test_engines.py)")
        engines.remove("spark")
    benchmark(older, newer, engines, args.repeats, args.out)
    print(f"written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
