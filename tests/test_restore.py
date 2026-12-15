"""The restore drill: an archived zip comes back intact and rebuilds the same bronze file."""

import hashlib
import json
import shutil
import zipfile
from pathlib import Path

import pytest

from grumble import drive, restore
from grumble.ingest import bronze

FIXTURE = Path(__file__).parent / "fixtures" / "complaints_sample.csv"
DAY = "2026-12-09"


class FakeArchive:
    """A Drive folder in memory, holding whatever files a test puts in it."""

    def __init__(self, files: dict[str, bytes]) -> None:
        self.data = files

    def folder(self, name: str) -> str:
        return "folder"

    def files(self, folder_id: str) -> list[drive.Remote]:
        return [
            drive.Remote(name, name, hashlib.md5(b, usedforsecurity=False).hexdigest())
            for name, b in self.data.items()
        ]

    def download(self, file_id: str, target: Path) -> None:
        target.write_bytes(self.data[file_id])


@pytest.fixture
def data(tmp_path: Path) -> Path:
    """A data folder after a download was landed in bronze and its zip pruned."""
    data = tmp_path / "data"
    raw = data / "raw" / "bulk" / DAY
    raw.mkdir(parents=True)
    with zipfile.ZipFile(raw / "complaints.csv.zip", "w") as zf:
        zf.write(FIXTURE, "complaints.csv")
    zipped = (raw / "complaints.csv.zip").read_bytes()
    manifest = {"snapshot_date": DAY, "sha256": hashlib.sha256(zipped).hexdigest()}
    (raw / "manifest.json").write_text(json.dumps(manifest))
    (data / "bronze").mkdir()
    bronze.load_snapshot(raw, data / "bronze")
    shutil.copyfile(raw / "complaints.csv.zip", tmp_path / "archived.zip")
    (raw / "complaints.csv.zip").unlink()  # pruned: only the manifest is left
    return data


class DamagedInTransfer(FakeArchive):
    """Lists each file's true MD5, but the bytes that arrive are damaged."""

    def download(self, file_id: str, target: Path) -> None:
        target.write_bytes(self.data[file_id][:-10] + b"0123456789")


def archive_of(data: Path) -> FakeArchive:
    zipped = (data.parent / "archived.zip").read_bytes()
    return FakeArchive({f"complaints-{DAY}.csv.zip": zipped})


def test_the_drill_restores_checks_and_rebuilds_the_same_bronze(data: Path):
    report = restore.drill(data, archive_of(data), "Grumble archive", DAY)

    assert report.snapshot == DAY
    assert report.rows == 4
    assert report.bytes > 0
    assert set(report.seconds) == {"download", "checksums", "bronze", "compare"}
    assert not (data / "restore-drill").exists()  # the scratch folder is removed
    assert not (data / "raw" / "bulk" / DAY / "complaints.csv.zip").exists()  # raw untouched


def test_a_damaged_copy_fails_the_checksum(data: Path):
    archive = DamagedInTransfer(archive_of(data).data)
    with pytest.raises(restore.RestoreError, match="MD5"):
        restore.drill(data, archive, "Grumble archive", DAY)
    assert not (data / "restore-drill").exists()


def test_a_copy_that_is_not_the_one_downloaded_fails_the_sha256(data: Path):
    """Drive's MD5 only proves the transfer; the manifest's SHA-256 proves it is the same file."""
    other = data.parent / "other.zip"
    with zipfile.ZipFile(other, "w") as zf:
        zf.writestr("complaints.csv", FIXTURE.read_text().replace("Mortgage", "Mortgages"))
    archive = FakeArchive({f"complaints-{DAY}.csv.zip": other.read_bytes()})
    with pytest.raises(restore.RestoreError, match="SHA-256"):
        restore.drill(data, archive, "Grumble archive", DAY)


def test_a_snapshot_missing_from_the_archive_is_reported(data: Path):
    with pytest.raises(restore.RestoreError, match="not in the archive"):
        restore.drill(data, FakeArchive({}), "Grumble archive", DAY)


def test_a_rebuild_that_differs_from_bronze_fails(data: Path):
    # bronze changed after the fact (it never should): the drill must notice
    path = data / "bronze" / "complaints" / f"snapshot_date={DAY}" / "complaints.parquet"
    import duckdb

    with duckdb.connect() as con:
        changed = con.sql(
            "SELECT * REPLACE (upper(product) AS product) FROM read_parquet(?)", params=[str(path)]
        )
        changed.write_parquet(f"{path}.new")
    Path(f"{path}.new").replace(path)
    with pytest.raises(restore.RestoreError, match="differs from bronze"):
        restore.drill(data, archive_of(data), "Grumble archive", DAY)


def test_the_drill_checks_a_copy_stored_as_changes(tmp_path: Path):
    """#32: the archived zip is compared with the copy rebuilt from the lake's change file."""
    data = tmp_path / "data"
    earlier = data / "raw" / "bulk" / "2026-11-25"
    earlier.mkdir(parents=True)
    with zipfile.ZipFile(earlier / "complaints.csv.zip", "w") as zf:
        zf.write(FIXTURE.with_name("complaints_sample_earlier.csv"), "complaints.csv")
    (earlier / "manifest.json").write_text(
        json.dumps({"snapshot_date": "2026-11-25", "sha256": "0" * 64})
    )
    (data / "bronze").mkdir()
    bronze.load_snapshot(earlier, data / "bronze")

    raw = data / "raw" / "bulk" / DAY
    raw.mkdir(parents=True)
    with zipfile.ZipFile(raw / "complaints.csv.zip", "w") as zf:
        zf.write(FIXTURE, "complaints.csv")
    zipped = (raw / "complaints.csv.zip").read_bytes()
    (raw / "manifest.json").write_text(
        json.dumps({"snapshot_date": DAY, "sha256": hashlib.sha256(zipped).hexdigest()})
    )
    assert bronze.load_snapshot(raw, data / "bronze").changes is not None
    (raw / "complaints.csv.zip").unlink()

    archive = FakeArchive({f"complaints-{DAY}.csv.zip": zipped})
    assert restore.drill(data, archive, "Grumble archive", DAY).rows == 4
