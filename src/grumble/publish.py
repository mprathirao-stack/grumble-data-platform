"""Publish small gold extracts for the web app: Parquet for charts, JSON for the headline numbers.

The site is static (Cloudflare Workers static assets, no range requests), so every file
must be small enough to download whole. The full warehouse stays local.
"""

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb

from grumble import (
    before_enforcement,
    companies,
    dashboard,
    desk,
    fair,
    forecast,
    journey,
    lake,
    metrics,
    paths,
    patterns,
    quality,
    tables,
    tracking,
)

MAX_FILE_BYTES = 5 * 1024 * 1024  # keep each published file a quick download


def _rows(con: duckdb.DuckDBPyConnection, sql: str) -> list[dict[str, Any]]:
    cursor = con.execute(sql)
    names = [d[0] for d in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def summary(con: duckdb.DuckDBPyConnection, layer: metrics.SemanticLayer) -> dict[str, Any]:
    """Headline numbers for the landing page. The three metrics come from the semantic layer."""
    [row] = _rows(
        con,
        """
        select
            count(distinct company_key)                         as companies,
            min(date_received)::varchar                         as first_complaint,
            max(date_received)::varchar                         as last_complaint,
            count(*) filter (where is_in_progress)              as in_progress,
            count(*) filter (where date_received >
                (select max(date_received) from gold.fct_complaints) - interval 30 day)
                                                                as last_30_days
        from gold.fct_complaints
        """,
    )
    [m] = layer.rows(metrics.METRICS)
    defined = {
        "complaints": m["complaints"],
        "timely_share": round(m["timely_response_rate"], 4),
        "credit_bureau_share": round(m["credit_bureau_share"], 4),
    }
    [snap] = _rows(
        con, "select max(snapshot_date)::varchar as snapshot_date from silver.stg_complaints"
    )
    return {**defined, **row, **snap}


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


def monthly_totals(layer: metrics.SemanticLayer) -> list[dict[str, Any]]:
    """Complaints per month, credit bureaus and everyone else, for the long-run chart."""
    months: dict[str, dict[str, Any]] = {}
    for row in layer.rows(
        ["complaints"], ["metric_time__month", "company__is_credit_bureau"], ["metric_time__month"]
    ):
        month = row["metric_time__month"].date().isoformat()
        out = months.setdefault(month, {"month": month, "credit_bureaus": 0, "other_companies": 0})
        out["credit_bureaus" if row["company__is_credit_bureau"] else "other_companies"] += row[
            "complaints"
        ]
    return list(months.values())


def pipeline_run(dbt_target: Path) -> dict[str, Any]:
    """What the last dbt build did (its run_results.json): models built, tests passed and warned."""
    path = dbt_target / "run_results.json"
    if not path.exists():
        return {}
    results = json.loads(path.read_text())
    # Every dbt command rewrites this file; `docs generate` marks every test "success", not
    # "pass", which the site would show as none passing. Only a build's results are published.
    which = results.get("args", {}).get("which")
    if which != "build":
        raise RuntimeError(
            f"{path} was written by `dbt {which}`, not `dbt build`: run dbt build last, and"
            " generate the docs with --target-path target/docs"
        )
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
        # tests set to warn: a known, explained difference (see the dbt docs), not a failure
        "tests_warned": sum(s["kind"] == "test" and s["status"] == "warn" for s in steps),
        "steps": steps,
    }


def history(con: duckdb.DuckDBPyConnection, raw_bulk: Path) -> dict[str, Any]:
    """Every stored snapshot, and what changed between consecutive ones."""
    sources = {
        m.parent.name: json.loads(m.read_text()).get("source", "cfpb")
        for m in raw_bulk.glob("*/manifest.json")
    }
    snapshots = _rows(
        con,
        """
        select snapshot_date::varchar as snapshot_date, complaints
        from silver.stg_copies order by snapshot_date
        """,
    )
    for snap in snapshots:
        snap["source"] = sources.get(snap["snapshot_date"], "cfpb")
    changes = _rows(
        con,
        """
        select from_snapshot::varchar as from_snapshot, to_snapshot::varchar as to_snapshot,
               complaints, added, removed, changed, response_changed, recategorized,
               company_changed, unchanged
        from gold.agg_snapshot_changes order by to_snapshot
        """,
    )
    transitions = _rows(
        con,
        """
        select from_snapshot::varchar as from_snapshot, to_snapshot::varchar as to_snapshot,
               from_response, to_response, complaints
        from gold.agg_response_transitions
        qualify row_number() over (partition by to_snapshot order by complaints desc) <= 8
        order by to_snapshot, complaints desc
        """,
    )
    return {"snapshots": snapshots, "changes": changes, "transitions": transitions}


def api_feed(con: duckdb.DuckDBPyConnection) -> dict[str, Any] | None:
    """The daily API pull: its window, the CFPB's health flags, the check against the bulk file,
    and when complaints arrive. None until the first pull."""
    window = _rows(
        con,
        """
        select min(date_received)::varchar as window_from, max(date_received)::varchar as window_to,
               max(pulled_at)::varchar as pulled_at, count(*) as complaints
        from silver.stg_api_complaints
        """,
    )[0]
    if not window["complaints"]:
        return None
    status = _rows(
        con,
        """
        select last_updated::varchar as last_updated, is_data_stale, has_data_issue
        from bronze_api.api_status order by pulled_at desc limit 1
        """,
    )[0]
    reconciliation = _rows(
        con,
        """
        select count(*) as days, min(date_received)::varchar as days_from,
               max(date_received)::varchar as days_to,
               coalesce(sum(in_both), 0)::bigint as in_both,
               coalesce(sum(api_only), 0)::bigint as api_only,
               coalesce(sum(bulk_only), 0)::bigint as bulk_only,
               coalesce(sum(date_mismatch), 0)::bigint as date_mismatch,
               coalesce(sum(response_differs), 0)::bigint as response_differs
        from gold.agg_api_reconciliation
        """,
    )[0]
    arrivals = _rows(
        con,
        """
        select weekday, hour_eastern as hour, per_day
        from gold.agg_arrivals_by_hour order by weekday, hour_eastern
        """,
    )
    return {**window, "status": status, "reconciliation": reconciliation, "arrivals": arrivals}


def publish_docs(
    dbt_target: Path, out_dir: Path, local: dict[Path, str] | None = None
) -> Path | None:
    """Copy dbt's single-file docs site to out_dir/dbt/index.html, with nothing about this machine.

    The docs are generated into their own folder (`dbt docs generate --static --target-path
    target/docs`), so they never overwrite the build's run_results.json.

    dbt's tracking ID for the machine is blanked, and local folders are replaced by the names a
    reader of the repo knows (`local`, longest first; by default the data folder becomes `data`
    and the project folder `.`): dbt writes absolute paths into the docs when it is given them,
    as in the project root, compiled file paths and the lake's location inside the SQL.
    """
    source = dbt_target / "docs" / "static_index.html"
    if not source.exists():
        return None
    html = re.sub(r'"user_id": "[^"]*"', '"user_id": null', source.read_text())
    local = local if local is not None else {paths.DATA_DIR: "data", paths.PROJECT_ROOT: "."}
    for folder, name in sorted(local.items(), key=lambda item: -len(str(item[0]))):
        html = html.replace(str(folder), name)
    target = out_dir / "dbt" / "index.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html)
    return target


def publish(
    warehouse: Path, dbt_target: Path, raw_bulk: Path, out_dir: Path, models: Path | None = None
) -> list[Path]:
    """Write the site's data files and return their paths. With `models`, the forecast's training
    run is logged to the experiment log there."""
    out_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(warehouse), read_only=True)
    layer = metrics.SemanticLayer(dbt_target / "semantic_manifest.json", con)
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
        "summary": summary(con, layer),
        "latest_days": latest_days(con),
        "monthly": monthly_totals(layer),
        "history": history(con, raw_bulk),
        "api": api_feed(con),
        "before_enforcement": before_enforcement.run(con),
        "fair": fair.run(con),
        "forecast": (forecasted := forecast.run(layer)),
        # the warehouse lives in the data folder, beside the lake's catalog
        "lake": lake.history(warehouse.parent),
        "pipeline": pipeline_run(dbt_target),
    }
    if models is not None and forecasted is not None:
        tracking.log_forecast(models, forecasted, tracking.data_version(con, warehouse.parent))
    # summaries are written beside the warehouse, in the data folder (grumble summaries)
    written.extend(companies.publish(con, out_dir, warehouse.parent / "summaries"))
    written.append(dashboard.publish(layer, out_dir))
    # its made-up examples are the ones approved on the desk, in the same data folder
    written.append(patterns.publish(con, warehouse.parent, out_dir))
    written.append(journey.publish(con, warehouse.parent, out_dir))
    written.extend(tables.publish(con, dbt_target / "manifest.json", out_dir, MAX_FILE_BYTES))
    written.append(quality.publish(paths.EVALS, out_dir))
    written.append(desk.publish(paths.DATA_DIR, out_dir))
    con.close()
    site_json = out_dir / "site.json"
    site_json.write_text(json.dumps(site, indent=2, default=str) + "\n")
    written.append(site_json)

    docs = publish_docs(dbt_target, out_dir)
    if docs is not None:
        written.append(docs)

    too_big = [p for p in written if p.stat().st_size > MAX_FILE_BYTES]
    if too_big:
        raise RuntimeError(f"published files over {MAX_FILE_BYTES:,} bytes: {too_big}")
    return written
