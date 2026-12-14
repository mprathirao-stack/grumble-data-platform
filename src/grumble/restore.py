"""Restore drill: prove an archived bulk file can be brought back and rebuilds the same bronze.

The cold archive (drive.py) is only worth having if a file can be restored from it. The drill:

1. downloads one archived zip into a scratch folder (data/restore-drill), never into raw/;
2. checks it twice: Drive's MD5 proves the transfer, and the SHA-256 in the original download's
   manifest (kept after the zip is pruned) proves it is the same file the CFPB published;
3. rebuilds bronze from it in the scratch folder, with the same code as the daily run;
4. compares the rebuild with the lake's bronze file: the same rows, and the same values in every
   column (only _loaded_at, the time of loading, may differ);
5. deletes the scratch folder, and reports the time each step took.

It reads the data folder and the archive and writes only to the scratch folder.
"""

import hashlib
import json
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import duckdb

from grumble import drive
from grumble.ingest import bronze

LOAD_TIME_COLUMN = "_loaded_at"  # the one column a rebuild changes


class Archive(Protocol):
    """What the drill needs from the archive: read only (drive.Drive provides it)."""

    def folder(self, name: str) -> str: ...
    def files(self, folder_id: str) -> list[drive.Remote]: ...
    def download(self, file_id: str, target: Path) -> None: ...


class RestoreError(RuntimeError):
    """The drill failed: the archive is missing the file, the file is damaged, or it differs."""


@dataclass
class Report:
    snapshot: str
    bytes: int = 0
    rows: int = 0
    seconds: dict[str, float] = field(default_factory=dict)


def drill(data_dir: Path, archive: Archive, folder_name: str, snapshot: str) -> Report:
    manifest_path = data_dir / "raw" / "bulk" / snapshot / "manifest.json"
    lake_file = (
        data_dir / "bronze" / "complaints" / f"snapshot_date={snapshot}" / "complaints.parquet"
    )
    if not manifest_path.exists() or not lake_file.exists():
        raise RestoreError(f"no manifest or bronze file for {snapshot} to check a restore against")
    manifest = json.loads(manifest_path.read_text())

    name = drive.archive_name(Path(snapshot) / "complaints.csv.zip")
    remote = {r.name: r for r in archive.files(archive.folder(folder_name))}.get(name)
    if remote is None:
        raise RestoreError(f"{name} is not in the archive")

    scratch = data_dir / "restore-drill"
    shutil.rmtree(scratch, ignore_errors=True)
    restored = scratch / "raw" / snapshot
    restored.mkdir(parents=True)
    report = Report(snapshot)
    try:
        with _timed(report, "download"):
            archive.download(remote.id, restored / "complaints.csv.zip")
        zipped = restored / "complaints.csv.zip"
        report.bytes = zipped.stat().st_size

        with _timed(report, "checksums"):
            if drive.md5(zipped) != remote.md5:
                raise RestoreError(f"{name}: MD5 differs from the archive's: damaged in transfer")
            if _sha256(zipped) != manifest["sha256"]:
                raise RestoreError(
                    f"{name}: SHA-256 differs from the download's manifest: not the same file"
                )
        shutil.copyfile(manifest_path, restored / "manifest.json")

        with _timed(report, "bronze"):
            (scratch / "bronze").mkdir()
            rebuilt = bronze.load_snapshot(restored, scratch / "bronze")
        report.rows = rebuilt.rows

        with _timed(report, "compare"):
            if _fingerprint(rebuilt.path) != _fingerprint(lake_file):
                raise RestoreError(
                    f"the bronze rebuilt from {name} differs from bronze in the lake"
                )
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return report


class _timed:
    def __init__(self, report: Report, step: str) -> None:
        self.report, self.step = report, step

    def __enter__(self) -> None:
        self.start = time.monotonic()

    def __exit__(self, *_: object) -> None:
        self.report.seconds[self.step] = round(time.monotonic() - self.start, 1)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    for chunk in drive.chunks(path):
        digest.update(chunk)
    return digest.hexdigest()


def _fingerprint(parquet: Path) -> list[tuple]:
    """The row count, and per column a count of values and a sum of their hashes: equal
    fingerprints mean the same values in every column (bar a hash collision)."""
    with duckdb.connect() as con:
        columns = [
            c[0]
            for c in con.sql(
                "DESCRIBE SELECT * FROM read_parquet(?)", params=[str(parquet)]
            ).fetchall()
            if c[0] != LOAD_TIME_COLUMN
        ]
        # column names come from the file's own schema, quoted; the path is a parameter
        parts = ", ".join(f'count("{c}"), sum(hash("{c}"))' for c in columns)  # nosec: see above
        return con.sql(
            f"SELECT count(*), {parts} FROM read_parquet(?)", params=[str(parquet)]
        ).fetchall()
