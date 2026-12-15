"""Bronze as an Apache Iceberg table: one commit per CFPB release, readable at any past commit.

Bronze files are written as Parquet (bronze.py) and then *registered* in the Iceberg table
`bronze.complaints` without being rewritten (PyIceberg's add_files): the table is the same files,
plus metadata that records which files make up each version of the table.

- The catalog is a SQLite file (PyIceberg's SQL catalog): no server to run. With
  GRUMBLE_CATALOG=rest the lake lives instead in S3 object storage behind an Iceberg REST catalog
  (lakehouse.py, #66): each bronze file is uploaded into the table's folder in the bucket, then
  registered the same way, and readers find the table through the catalog.
- One commit per CFPB release, partitioned by _snapshot_date. A commit carries the release date, so
  the lake's history reads as "added the Dec 9 release", not just an id.
- Schema evolution: an older file with columns the table lacks (copies from before 2026 have
  "consumer disputed" and consent) widens the table schema first; newer files read those as null.
- Readers without catalog support (DuckDB, so dbt) find the current version from
  metadata/version-hint.text, the convention of Iceberg's file-system catalog, written on every
  commit.
- Time travel: dbt can rebuild the warehouse from any past commit
  (`dbt build --vars '{lake_snapshot_id: <id>}'`).
- Changes, not full copies (#32): after the first, a copy's file holds only its changes, with a
  _change column (bronze.py). The table always has that column, so models can read it before the
  first change file arrives; in a full copy it is null.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
from pyiceberg.catalog import Catalog
from pyiceberg.catalog.rest import RestCatalog
from pyiceberg.catalog.sql import SqlCatalog
from pyiceberg.table import Table

from grumble import lakehouse
from grumble.ingest import bronze

NAMESPACE = "bronze"
TABLE = f"{NAMESPACE}.complaints"
PARTITION_COLUMN = "_snapshot_date"
RELEASE_PROPERTY = "grumble.cfpb-release"  # the CFPB release a commit added


def catalog(data_dir: Path) -> Catalog:
    """The lake's catalog. Tables live under data_dir (bronze.complaints in data_dir/bronze/...),
    or, with GRUMBLE_CATALOG=rest, in the lakehouse's bucket, wherever its catalog puts them."""
    if lakehouse.is_on():
        return RestCatalog("grumble", **lakehouse.pyiceberg_properties())
    data_dir = data_dir.resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    return SqlCatalog(
        "grumble",
        uri=f"sqlite:///{data_dir / 'catalog.db'}",
        warehouse=data_dir.as_uri(),
    )


def bronze_files(data_dir: Path) -> list[Path]:
    """Every finished bronze file, oldest release first (unfinished ones end in .part)."""
    return sorted((data_dir / "bronze" / "complaints").glob("*/complaints.parquet"))


def bronze_schema(path: Path) -> pa.Schema:
    """A bronze file's schema with every column optional: bronze holds raw values, any of which
    can be missing, and Iceberg can only add optional columns to an existing table."""
    schema = pq.read_schema(path)
    return pa.schema([field.with_nullable(True) for field in schema])


def _table(cat: Catalog, first_file: Path) -> Table:
    if cat.table_exists(TABLE):
        return cat.load_table(TABLE)
    cat.create_namespace_if_not_exists(NAMESPACE)
    schema = bronze_schema(first_file)
    if bronze.CHANGE_COLUMN not in schema.names:
        schema = schema.append(pa.field(bronze.CHANGE_COLUMN, pa.string()))
    table = cat.create_table(TABLE, schema=schema)
    with table.update_spec() as spec:
        spec.add_identity(PARTITION_COLUMN)
    return table


def write_version_hint(table: Table) -> Path:
    """Point readers without a catalog at the current metadata file."""
    metadata = Path(table.metadata_location.removeprefix("file://"))
    hint = metadata.parent / "version-hint.text"
    # no newline: DuckDB reads the file's whole content as the version name
    hint.write_text(metadata.name.removesuffix(".metadata.json"))
    return hint


def stored_path(table: Table, path: Path) -> str:
    """Where a bronze file is in the table: the file itself, or its copy in the bucket (under the
    table's own folder, in the same snapshot_date=<day> folder as on disk)."""
    if not lakehouse.is_on():
        return str(path.resolve())
    return f"{table.location().rstrip('/')}/data/{path.parent.name}/{path.name}"


def upload(table: Table, path: Path, dest: str) -> None:
    """Copy a bronze file into the bucket, through the table's own S3 client."""
    with path.open("rb") as src, table.io.new_output(dest).create(overwrite=True) as out:
        while chunk := src.read(16 << 20):
            out.write(chunk)


@dataclass(frozen=True)
class Registered:
    path: Path
    release: str
    rows: int


def register(data_dir: Path) -> list[Registered]:
    """Add every bronze file not yet in the table, one commit each. Safe to run again."""
    files = bronze_files(data_dir)
    if not files:
        return []
    cat = catalog(data_dir)
    table = _table(cat, files[0])
    if bronze.CHANGE_COLUMN not in table.schema().column_names:  # a lake from before #32
        with table.update_schema() as update:
            update.union_by_name(pa.schema([pa.field(bronze.CHANGE_COLUMN, pa.string())]))
    known = (
        set(table.inspect.files().column("file_path").to_pylist()) if table.snapshots() else set()
    )
    added: list[Registered] = []
    for path in files:
        stored = stored_path(table, path)
        if path.resolve().as_uri() in known or stored in known:
            continue
        if stored.startswith("s3://"):
            upload(table, path, stored)
        with table.update_schema() as update:
            update.union_by_name(
                bronze_schema(path)
            )  # a no-op unless the file has columns the table lacks
        release = path.parent.name.removeprefix("snapshot_date=")
        table.add_files([stored], snapshot_properties={RELEASE_PROPERTY: release})
        added.append(Registered(path, release, pq.ParquetFile(path).metadata.num_rows))
    if not lakehouse.is_on():  # readers of the REST lake ask the catalog
        write_version_hint(table)
    return added


def history(data_dir: Path) -> dict[str, Any] | None:
    """The table's commits, oldest first, and what it holds now. None before the first commit."""
    if not lakehouse.is_on() and not (data_dir / "catalog.db").exists():
        return None
    cat = catalog(data_dir)
    if not cat.table_exists(TABLE):
        return None
    table = cat.load_table(TABLE)
    current = table.current_snapshot()
    if current is None:
        return None
    stored = {c.date: c for c in bronze.copies(data_dir / "bronze")}
    commits = []
    for snap in sorted(table.snapshots(), key=lambda s: s.sequence_number or 0):  # oldest first
        props = snap.summary.additional_properties if snap.summary else {}
        copy = stored.get(props.get(RELEASE_PROPERTY, ""))
        commits.append(
            {
                "snapshot_id": str(snap.snapshot_id),  # 64-bit: a string, so JavaScript keeps it
                "committed_at": datetime.fromtimestamp(snap.timestamp_ms / 1000, UTC).isoformat(
                    timespec="seconds"
                ),
                "operation": snap.summary.operation.value if snap.summary else None,
                "release": props.get(RELEASE_PROPERTY),
                "added_rows": int(props.get("added-records", 0)),
                "total_rows": int(props.get("total-records", 0)),
                "schema_id": snap.schema_id,
                # how the copy is stored, its size on disk and the complaints it holds (#32)
                "stored_as": ("changes" if copy.changes else "full") if copy else None,
                "bytes": copy.path.stat().st_size if copy else None,
                "copy_rows": bronze.copy_rows(copy.path) if copy else None,
            }
        )
    return {
        "table": TABLE,
        "format_version": table.format_version,
        "current_snapshot_id": str(current.snapshot_id),
        "schemas": len(table.schemas()),
        "columns": len(table.schema().fields),
        "partitioned_by": PARTITION_COLUMN,
        "commits": commits,
    }
