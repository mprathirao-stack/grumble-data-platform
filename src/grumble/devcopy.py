"""Copy production data into the dev folder, so local work never touches the scheduled run's data.

The scheduled run keeps its data in its own folder (CFPB_DATA_DIR in the Airflow service's
settings); local commands default to data-dev/ (paths.py). `grumble dev-copy` fills data-dev from
production:

- the warehouse is copied by DuckDB while it holds the production file open read-only, so a run
  writing to it at the same moment makes the copy stop instead of copying half a file;
- bronze Parquet files are hard-linked, not copied: a landed file is never rewritten (bronze.py),
  so sharing it costs no space and cannot change production;
- the enforcement copies, the same-day check copy (the API reconciliation reads it) and the raw
  files' manifests are copied; the zips themselves are not needed, their rows are in bronze;
- the Iceberg lake is NOT copied. Its catalog and metadata record absolute paths, so a copy would
  point at production's files and a dev commit would write into production's table. Dev registers
  the same bronze files in a lake of its own instead.

Nothing in production is ever written.
"""

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

import duckdb

from grumble import lake


class DevCopyError(RuntimeError):
    """The copy was refused; nothing was changed."""


@dataclass(frozen=True)
class Copied:
    bronze_files: int
    manifests: int
    lake_commits: int


def copy_to_dev(prod: Path, dev: Path, replace: bool = False) -> Copied:
    """Fill dev from prod. Refuses the same folder, and an existing dev folder unless replace."""
    prod, dev = prod.resolve(), dev.resolve()
    if prod == dev:
        raise DevCopyError(f"production and dev are the same folder ({dev}); set CFPB_DATA_DIR")
    if not (prod / "warehouse.duckdb").exists():
        raise DevCopyError(f"no warehouse in {prod}: is that the production data folder?")
    if dev.exists() and any(dev.iterdir()):
        if not replace:
            raise DevCopyError(f"{dev} already has data; pass --replace to start it over")
        shutil.rmtree(dev)
    dev.mkdir(parents=True, exist_ok=True)

    _copy_warehouse(prod / "warehouse.duckdb", dev / "warehouse.duckdb")

    bronze_files = 0
    for src in sorted(prod.glob("bronze/complaints/snapshot_date=*/complaints.parquet")):
        target = dev / src.relative_to(prod)
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(src, target)
        except OSError:  # another disk: hard links can't cross it, so copy
            shutil.copy2(src, target)
        bronze_files += 1
    for folder in (Path("bronze/enforcement"), Path("check")):  # check: rewritten daily, so copied
        if (prod / folder).exists():
            shutil.copytree(prod / folder, dev / folder)
    manifests = 0
    for src in sorted(prod.glob("raw/bulk/*/manifest.json")):
        target = dev / src.relative_to(prod)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
        manifests += 1

    return Copied(bronze_files, manifests, len(lake.register(dev)))


def _copy_warehouse(src: Path, target: Path) -> None:
    with duckdb.connect() as con:
        try:
            con.execute("ATTACH ? AS prod (READ_ONLY)", [str(src)])
        except duckdb.Error as error:
            raise DevCopyError(
                "the production warehouse is in use (a run may be writing to it); try again "
                f"later: {str(error).splitlines()[0]}"
            ) from error
        con.execute("ATTACH ? AS dev", [str(target)])
        con.execute("COPY FROM DATABASE prod TO dev")
        con.execute("DETACH dev")
        con.execute("DETACH prod")
