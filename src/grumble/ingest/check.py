"""A same-day copy of the bulk file, kept only to check the API pull against.

The API pull is compared with the bulk file complaint by complaint, so the copy must be from the
same day: against an older one, every complaint published since and every response changed since
would count as a difference. The lake stores the newest copy only as its changes, and on some days
it gets none (GRUMBLE_BULK_EVERY_DAYS, or a day the CFPB publishes no new file). So each day the
newest bulk file is also kept whole as one Parquet file in data/check/, replacing the previous
day's: written out from the lake when the lake has that day's copy, otherwise downloaded (and the
download deleted). It is never added to the lake or the history.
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
            # the lake already has exactly this file, perhaps as changes: write it out in full
            bronze.write_copy(bronze_dir, day, target)
            how = "reused the lake's copy"
        else:
            downloads = check_dir / "raw"
            shutil.rmtree(downloads, ignore_errors=True)  # never compare against a stale download
            manifest = bulk.fetch(downloads, url=url, client=client)
            if manifest is None:  # cannot happen with an empty folder; refuse to guess
                raise RuntimeError("the check copy was not downloaded")
            # always in full: the check copy is read on its own, never as changes
            bronze.load_snapshot(downloads / manifest.snapshot_date, check_dir, as_changes=False)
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
