"""A same-day copy of the bulk file, kept only to check the API pull against.

The lake keeps a full copy of the bulk file once a week (a daily one would fill the disk). The API
pull runs daily, so comparing it with a copy up to a week old would count every complaint published
since, and every response changed since, as a difference. So each day the newest bulk file is also
turned into one Parquet file in data/check/, replacing the previous day's, and the download is
deleted. It is never added to the lake or the history; only the API reconciliation reads it.
"""

import shutil
from dataclasses import dataclass
from pathlib import Path

import httpx

from grumble.ingest import bronze, bulk


@dataclass
class CheckCopy:
    path: Path
    snapshot_date: str
    how: str  # "already current", "reused the lake's copy" or "downloaded"


def parquet_for(check_dir: Path, day: str) -> Path:
    return check_dir / "complaints" / f"snapshot_date={day}" / "complaints.parquet"


def current(check_dir: Path) -> Path | None:
    """The check copy on disk, if any (there is at most one)."""
    found = sorted(check_dir.glob("complaints/snapshot_date=*/complaints.parquet"))
    return found[-1] if found else None


def refresh(
    raw_bulk: Path,
    bronze_dir: Path,
    check_dir: Path,
    url: str = bulk.BULK_URL,
    client: httpx.Client | None = None,
) -> CheckCopy:
    """Make data/check hold today's bulk file as Parquet, and nothing else."""
    own_client = client is None
    client = client or httpx.Client(
        headers={"User-Agent": bulk.USER_AGENT}, follow_redirects=True, timeout=120
    )
    try:
        head = client.head(url)
        head.raise_for_status()
        last_modified = head.headers["last-modified"]
        day = bulk.snapshot_date_from_http(last_modified)
        target = parquet_for(check_dir, day)
        if target.exists():
            return CheckCopy(target, day, "already current")

        newest = bulk.latest_manifest(raw_bulk)
        landed = bronze_dir / "complaints" / f"snapshot_date={day}" / "complaints.parquet"
        if newest and newest.last_modified == last_modified and landed.exists():
            # a weekly-copy day: the lake already has exactly this file
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(landed, target)
            how = "reused the lake's copy"
        else:
            downloads = check_dir / "raw"
            shutil.rmtree(downloads, ignore_errors=True)  # never compare against a stale download
            manifest = bulk.fetch(downloads, url=url, client=client)
            if manifest is None:  # cannot happen with an empty folder; refuse to guess
                raise RuntimeError("the check copy was not downloaded")
            bronze.load_snapshot(downloads / manifest.snapshot_date, check_dir)
            shutil.rmtree(downloads)  # the zip is only needed to make the Parquet file
            target = parquet_for(check_dir, manifest.snapshot_date)
            day = manifest.snapshot_date
            how = "downloaded"
    finally:
        if own_client:
            client.close()

    for old in check_dir.glob("complaints/snapshot_date=*"):
        if old != target.parent:
            shutil.rmtree(old)
    return CheckCopy(target, day, how)
