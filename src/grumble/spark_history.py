"""The complaint history built as a PySpark job, on Sail locally and on Spark in CI (#65).

dbt builds `gold.dim_complaint_history` in DuckDB: one row per version of each complaint, with the
copies it was valid between (a type 2 slowly changing dimension). This builds the same table as a
PySpark job and checks that it is identical, row for row.

1. **Export.** The model's two inputs, `silver.stg_complaint_changes` (one row per change to a
   complaint per copy of the bulk file) and `silver.stg_copies`, are written from the warehouse to
   Parquet, since Spark can't read a DuckDB file.
2. **Job.** PySpark reads them, finds where each complaint's fingerprint changes (a window over each
   complaint's changes in copy order), numbers the versions, and works out when each complaint was
   last seen; then writes the history as Parquet. The same code runs on Sail or on Spark.
3. **Check.** DuckDB compares the job's table with dbt's both ways (`EXCEPT ALL`): every row must be
   in both, as often in each. Only dbt's two bookkeeping columns are left out.

    uv run --group bench python -m grumble.spark_history                # Sail
    uv run --group bench python -m grumble.spark_history --engine spark # needs Java 17+

Timings go to bench/spark-history.json; docs/engine-benchmark.md has the results.
"""

from __future__ import annotations

import argparse
import json
import os
import resource
import shutil
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb

from grumble import engines

# dim_complaint_history's columns, in order; _model_checksum and _copies_key are dbt's bookkeeping
COLUMNS = (
    "complaint_id",
    "valid_from",
    "valid_to",
    "version",
    "product",
    "sub_product",
    "issue",
    "sub_issue",
    "company",
    "state",
    "tags",
    "company_response",
    "company_public_response",
    "is_timely",
    "version_hash",
    "last_seen",
    "is_removed",
)
CHANGE_COLUMNS = (
    "complaint_id",
    "snapshot_date",
    "change",
    *COLUMNS[4:15],  # product .. version_hash
)


def export(warehouse: Path, folder: Path) -> tuple[Path, Path, int]:
    """Write the model's two inputs as Parquet. Returns their paths and the number of changes."""
    folder.mkdir(parents=True, exist_ok=True)
    changes, copies = folder / "changes.parquet", folder / "copies.parquet"
    with duckdb.connect(str(warehouse), read_only=True) as con:
        # nosec: the column names are the constants above; the paths are bound parameters
        con.execute(
            f"COPY (SELECT {', '.join(CHANGE_COLUMNS)} FROM silver.stg_complaint_changes) TO ?",
            [str(changes)],
        )
        con.execute(
            "COPY (SELECT snapshot_date, previous_snapshot FROM silver.stg_copies) TO ?",
            [str(copies)],
        )
        found = con.execute("SELECT count(*) FROM silver.stg_complaint_changes").fetchall()
    return changes, copies, int(found[0][0])


def history(spark: Any, changes_path: str, copies_path: str) -> Any:
    """The type 2 history as a PySpark DataFrame: the dbt model's logic, step for step."""
    from pyspark.sql import Window
    from pyspark.sql import functions as F

    changes = spark.read.parquet(changes_path)
    copies = spark.read.parquet(copies_path)
    in_order = Window.partitionBy("complaint_id").orderBy("snapshot_date")

    # a new version starts where the fingerprint differs from the change before (a change to a
    # column outside the fingerprint, a ZIP code say, is not a new version)
    present = changes.where(F.col("change") != "removed")
    starts = present.withColumn("previous_hash", F.lag("version_hash").over(in_order)).where(
        F.col("previous_hash").isNull() | (F.col("previous_hash") != F.col("version_hash"))
    )

    latest = copies.agg(F.max("snapshot_date").alias("latest"))

    # the last copy that still had the complaint: the newest copy, unless its last change removed it
    last = changes.groupBy("complaint_id").agg(
        F.max_by("change", "snapshot_date").alias("last_change"),
        F.max("snapshot_date").alias("last_date"),
    )
    last_seen = (
        last.join(copies, last["last_date"] == copies["snapshot_date"])
        .crossJoin(latest)
        .select(
            "complaint_id",
            F.when(F.col("last_change") == "removed", F.col("previous_snapshot"))
            .otherwise(F.col("latest"))
            .alias("last_seen"),
        )
    )

    return (
        starts.withColumn("valid_from", F.col("snapshot_date"))
        .withColumn("valid_to", F.lead("snapshot_date").over(in_order))
        .withColumn("version", F.row_number().over(in_order).cast("bigint"))
        .join(last_seen, on="complaint_id")
        .crossJoin(latest)
        .withColumn("is_removed", F.col("last_seen") < F.col("latest"))
        .select(*COLUMNS)
    )


def differences(warehouse: Path, built: Path) -> dict[str, int]:
    """Rows in only one of the two tables (counting repeats), and each table's size."""
    cols = ", ".join(COLUMNS)
    job = f"SELECT {cols} FROM read_parquet(?)"
    dbt = f"SELECT {cols} FROM gold.dim_complaint_history"
    files = str(built / "*.parquet")
    with duckdb.connect(str(warehouse), read_only=True) as con:
        con.execute(f"SET memory_limit = '{engines.DUCKDB_MEMORY}'")  # nosec: a constant
        # nosec (these four queries): only the column names above are pasted in; the path is bound
        only_job = con.execute(f"SELECT count(*) FROM ({job} EXCEPT ALL {dbt})", [files]).fetchall()
        only_dbt = con.execute(  # nosec: as above
            f"SELECT count(*) FROM ({dbt} EXCEPT ALL {job})", [files]
        ).fetchall()
        job_rows = con.execute(f"SELECT count(*) FROM ({job})", [files]).fetchall()
        dbt_rows = con.execute(f"SELECT count(*) FROM ({dbt})").fetchall()
    return {
        "job_rows": int(job_rows[0][0]),
        "dbt_rows": int(dbt_rows[0][0]),
        "only_in_job": int(only_job[0][0]),
        "only_in_dbt": int(only_dbt[0][0]),
    }


def run(engine: str, warehouse: Path, work: Path) -> dict[str, Any]:
    """Export, run the job on one engine, check it. Its timings and the comparison."""
    shutil.rmtree(work, ignore_errors=True)
    t0 = time.perf_counter()
    changes, copies, changes_rows = export(warehouse, work / "inputs")
    t1 = time.perf_counter()
    spark, stop = engines.spark_session(engine)
    t2 = time.perf_counter()
    try:
        out = work / "history"
        history(spark, str(changes), str(copies)).write.mode("overwrite").parquet(str(out))
        t3 = time.perf_counter()
        peak = max(
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,  # Spark's Java process
        )  # the most memory held up to the end of the job (Linux: KiB), the check not included
    finally:
        stop()
    checked = differences(warehouse, out)
    t4 = time.perf_counter()
    return {
        "engine": engine,
        "version": engines.versions([engine])[engine],
        "changes_in": changes_rows,
        **checked,
        "identical": checked["only_in_job"] == 0 and checked["only_in_dbt"] == 0,
        "export_s": round(t1 - t0, 2),
        "startup_s": round(t2 - t1, 2),
        "job_s": round(t3 - t2, 2),
        "check_s": round(t4 - t3, 2),
        "peak_gb": round(peak * 1024 / 1e9, 2),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="grumble.spark_history", description=__doc__.split("\n")[0]
    )
    parser.add_argument("--engine", choices=("sail", "spark"), default="sail")
    parser.add_argument("--warehouse", type=Path, help="default: the data folder's warehouse")
    parser.add_argument("--work", type=Path, help="default: <data>/spark-history")
    parser.add_argument("--out", type=Path, default=Path("bench") / "spark-history.json")
    parser.add_argument("--label", default="lake", help="what was measured, e.g. lake or fixture")
    args = parser.parse_args(argv)
    from grumble import paths

    warehouse = args.warehouse or paths.WAREHOUSE
    result = run(args.engine, warehouse, args.work or paths.DATA_DIR / "spark-history")
    result |= {
        "data": args.label,
        "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "machine": {"cpus": os.cpu_count(), "memory_gb": round(engines.memory_bytes() / 1e9)},
    }
    print(json.dumps(result, indent=1))
    found = json.loads(args.out.read_text()) if args.out.exists() else {}
    found[f"{args.engine}/{args.label}"] = result
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(found, indent=1, sort_keys=True) + "\n")
    return 0 if result["identical"] else 1


if __name__ == "__main__":
    sys.exit(main())
