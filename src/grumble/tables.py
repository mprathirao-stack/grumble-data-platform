"""The published tables as downloads in open formats (#38).

Every gold and reference table is written to the site's data folder as Parquet and CSV, with an
index (tables/index.json) that carries each table's description, spec (grain, owner, freshness),
columns and row count, taken from dbt's manifest and the warehouse itself. The in-browser SQL page
(#37) queries the same Parquet files.

Rows are sorted on every column, so the same data always gives the same bytes (a rerun publishes
nothing new). A CSV larger than the site's file limit is gzip-compressed instead (most systems
open .csv.gz with a double-click). The two complaint-level tables are tens of millions of rows,
far over the limit, so they are listed with the way to get them rather than published.
"""

import json
from pathlib import Path
from typing import Any

import duckdb

SCHEMAS = ("gold", "reference")
NOT_PUBLISHED = {
    "fct_complaints": (
        "One row per complaint, about 20 million rows: too big to host here. Download the CFPB's "
        "bulk file, or build the warehouse with the commands in the README."
    ),
    "dim_complaint_history": (
        "One row per complaint and stored copy, over 20 million rows: too big to host here. "
        "Build the warehouse with the commands in the README."
    ),
}


def specs(manifest: Path) -> dict[str, dict[str, Any]]:
    """Description, spec and column descriptions per table name, from dbt's manifest."""
    if not manifest.exists():
        return {}
    nodes = json.loads(manifest.read_text())["nodes"].values()
    return {
        n["name"]: {
            "description": n.get("description") or "",
            "spec": (n.get("config", {}).get("meta") or {}).get("spec") or {},
            "columns": {c: v.get("description") or "" for c, v in n.get("columns", {}).items()},
        }
        for n in nodes
        if n["resource_type"] in ("model", "seed") and n.get("schema") in SCHEMAS
    }


def publish(
    con: duckdb.DuckDBPyConnection, manifest: Path, out_dir: Path, max_bytes: int
) -> list[Path]:
    """Write every published table as Parquet and CSV under out_dir/tables, and their index."""
    folder = out_dir / "tables"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.iterdir():  # a table dropped from the warehouse must not linger
        old.unlink()
    meta = specs(manifest)
    written: list[Path] = []
    tables: list[dict[str, Any]] = []
    not_published: list[dict[str, Any]] = []
    names = con.execute(
        "select table_schema, table_name from information_schema.tables "
        "where table_schema in ('gold', 'reference') order by 1, 2"
    ).fetchall()
    for schema, name in names:
        info = meta.get(name, {})
        # nosec: schema and table names come from the warehouse's own catalogue, never from input
        source = f'"{schema}"."{name}"'
        rows = con.execute(f"select count(*) from {source}").fetchall()[0][0]
        if name in NOT_PUBLISHED:
            not_published.append({"name": name, "rows": rows, "reason": NOT_PUBLISHED[name]})
            continue
        query = f"select * from {source} order by all"  # nosec: as above
        base = f"{schema}.{name}"
        parquet = folder / f"{base}.parquet"
        con.execute(f"copy ({query}) to '{parquet}' (format parquet, compression zstd)")
        csv = folder / f"{base}.csv"
        con.execute(f"copy ({query}) to '{csv}' (header)")
        if csv.stat().st_size > max_bytes:
            csv.unlink()
            csv = folder / f"{base}.csv.gz"
            con.execute(f"copy ({query}) to '{csv}' (header, compression gzip)")
        written += [parquet, csv]
        described = info.get("columns", {})
        tables.append(
            {
                "name": name,
                "schema": schema,
                "description": info.get("description", ""),
                "grain": info.get("spec", {}).get("grain"),
                "owner": info.get("spec", {}).get("owner"),
                "freshness": info.get("spec", {}).get("freshness"),
                "rows": rows,
                "columns": [
                    {"name": c, "type": t, "description": described.get(c, "")}
                    for c, t in con.execute(
                        "select column_name, data_type from information_schema.columns "
                        "where table_schema = ? and table_name = ? order by ordinal_position",
                        [schema, name],
                    ).fetchall()
                ],
                "files": [
                    {"format": fmt, "path": f"tables/{p.name}", "bytes": p.stat().st_size}
                    for fmt, p in (("parquet", parquet), ("csv", csv))
                ],
            }
        )
    index = folder / "index.json"
    index.write_text(
        json.dumps({"tables": tables, "not_published": not_published}, indent=2) + "\n"
    )
    return [*written, index]
