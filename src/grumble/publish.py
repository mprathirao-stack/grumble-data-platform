"""Publish small gold extracts for the web app: Parquet for charts, JSON for the headline numbers.

The site is static (Cloudflare Workers static assets, no range requests), so every file
must be small enough to download whole. The full warehouse stays local.
"""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb

MAX_FILE_BYTES = 5 * 1024 * 1024  # keep each published file a quick download


def _rows(con: duckdb.DuckDBPyConnection, sql: str) -> list[dict[str, Any]]:
    cursor = con.execute(sql)
    names = [d[0] for d in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def summary(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """Headline numbers for the landing page."""
    [row] = _rows(
        con,
        """
        select
            count(*)                                            as complaints,
            count(distinct company_key)                         as companies,
            min(date_received)::varchar                         as first_complaint,
            max(date_received)::varchar                         as last_complaint,
            count(*) filter (where is_in_progress)              as in_progress,
            round(avg(is_timely::int), 4)                       as timely_share,
            count(*) filter (where date_received >
                (select max(date_received) from gold.fct_complaints) - interval 30 day)
                                                                as last_30_days
        from gold.fct_complaints
        """,
    )
    [bureaus] = _rows(
        con,
        """
        select round(avg(c.is_credit_bureau::int), 4) as credit_bureau_share
        from gold.fct_complaints f join gold.dim_company c using (company_key)
        """,
    )
    [snap] = _rows(
        con, "select max(snapshot_date)::varchar as snapshot_date from silver.stg_complaints"
    )
    return {**row, **bureaus, **snap}


def latest_days(con: duckdb.DuckDBPyConnection, days: int = 60) -> list[dict[str, Any]]:
    """Complaints received per day for the most recent days, by product family."""
    return _rows(
        con,
        f"""
        select f.date_received::varchar as day, p.product_family, count(*) as complaints
        from gold.fct_complaints f join gold.dim_product p using (product_key)
        where f.date_received > (select max(date_received) from gold.fct_complaints)
                                - interval {int(days)} day
        group by all order by day, complaints desc
        """,
    )


def monthly_totals(con: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    """Complaints per month, credit bureaus and everyone else, for the long-run chart."""
    return _rows(
        con,
        """
        select month_start::varchar as month,
               coalesce(sum(complaints) filter (where is_credit_bureau), 0)     as credit_bureaus,
               coalesce(sum(complaints) filter (where not is_credit_bureau), 0) as other_companies
        from gold.agg_monthly_by_family
        group by all order by month
        """,
    )


def pipeline_run(dbt_target: Path) -> dict[str, Any]:
    """What the last dbt build did, from its run_results.json: models built and tests passed."""
    path = dbt_target / "run_results.json"
    if not path.exists():
        return {}
    results = json.loads(path.read_text())
    steps = [
        {
            "name": r["unique_id"].split(".")[-1],
            "kind": r["unique_id"].split(".")[0],
            "status": r["status"],
            "seconds": round(r["execution_time"], 2),
        }
        for r in results["results"]
    ]
    return {
        "finished_at": results["metadata"]["generated_at"],
        "elapsed_seconds": round(results["elapsed_time"], 1),
        "models": sum(s["kind"] in ("model", "seed") for s in steps),
        "tests": sum(s["kind"] == "test" for s in steps),
        "tests_passed": sum(s["kind"] == "test" and s["status"] == "pass" for s in steps),
        "steps": steps,
    }


def publish(warehouse: Path, dbt_target: Path, raw_bulk: Path, out_dir: Path) -> list[Path]:
    """Write the site's data files and return their paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(warehouse), read_only=True)
    written: list[Path] = []

    monthly = out_dir / "monthly_by_family.parquet"
    con.execute(
        f"""
        COPY (select month_start, product_family, is_credit_bureau, complaints, timely,
                     closed_with_relief
              from gold.agg_monthly_by_family order by month_start, product_family)
        TO '{monthly}' (FORMAT parquet, COMPRESSION zstd)
        """
    )
    written.append(monthly)

    manifests = sorted(raw_bulk.glob("*/manifest.json"))
    source = json.loads(manifests[-1].read_text()) if manifests else {}
    site = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "source": {k: source.get(k) for k in ("url", "last_modified", "snapshot_date", "bytes")},
        "summary": summary(con),
        "latest_days": latest_days(con),
        "monthly": monthly_totals(con),
        "pipeline": pipeline_run(dbt_target),
    }
    con.close()
    site_json = out_dir / "site.json"
    site_json.write_text(json.dumps(site, indent=2, default=str) + "\n")
    written.append(site_json)

    too_big = [p for p in written if p.stat().st_size > MAX_FILE_BYTES]
    if too_big:
        raise RuntimeError(f"published files over {MAX_FILE_BYTES:,} bytes: {too_big}")
    return written
