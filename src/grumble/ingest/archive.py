"""Backfill history from past copies of the bulk file kept by the Internet Archive.

The CFPB only publishes today's file, so the history of each complaint (its status, the company's
response) is lost unless someone kept the old files. The Internet Archive's Wayback Machine did:
this module lists its captures and downloads the ones we ask for into raw/bulk/<date>/, next to
the live snapshots, with the same kind of manifest (source "internet-archive").

The snapshot date is the CFPB's own Last-Modified date for that file when the archive recorded it,
otherwise the capture date.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

import httpx

from grumble.ingest.bulk import (
    BULK_URL,
    USER_AGENT,
    Manifest,
    download,
    snapshot_date_from_http,
    write_manifest,
)

CDX_URL = "https://web.archive.org/cdx/search/cdx"


@dataclass(frozen=True)
class Capture:
    timestamp: str  # YYYYMMDDhhmmss, the archive's capture time (UTC)
    length: int  # compressed size of the archive record, roughly the file size

    @property
    def day(self) -> date:
        return datetime.strptime(self.timestamp[:8], "%Y%m%d").date()

    @property
    def url(self) -> str:
        # "id_" asks for the original bytes, without the archive's page wrapper.
        return f"https://web.archive.org/web/{self.timestamp}id_/{BULK_URL}"


def list_captures(client: httpx.Client) -> list[Capture]:
    """Every successful capture of the bulk file, oldest first."""
    response = client.get(
        CDX_URL,
        params={
            "url": BULK_URL.removeprefix("https://"),
            "output": "json",
            "fl": "timestamp,statuscode,length",
            "filter": "statuscode:200",
        },
    )
    response.raise_for_status()
    rows = response.json()[1:]  # the first row is the header
    return [Capture(timestamp=t, length=int(n)) for t, _, n in rows]


def pick(captures: list[Capture], days: list[date]) -> list[Capture]:
    """For each requested day, the capture closest to it (each capture at most once)."""
    chosen: list[Capture] = []
    for wanted in days:
        best = min(captures, key=lambda c: abs((c.day - wanted).days))
        if best not in chosen:
            chosen.append(best)
    return sorted(chosen, key=lambda c: c.timestamp)


def fetch_capture(capture: Capture, raw_dir: Path, client: httpx.Client) -> Manifest | None:
    """Download one capture into raw_dir/<snapshot date>/; None if that snapshot is on disk."""
    head = client.head(capture.url)
    head.raise_for_status()
    last_modified = head.headers.get("x-archive-orig-last-modified")
    snapshot = snapshot_date_from_http(last_modified) if last_modified else capture.day.isoformat()
    if (raw_dir / snapshot / "complaints.csv.zip").exists():
        return None
    size, sha256 = download(client, capture.url, raw_dir / snapshot, None)
    manifest = Manifest(
        url=capture.url,
        last_modified=last_modified or "",
        etag=None,
        snapshot_date=snapshot,
        bytes=size,
        sha256=sha256,
        downloaded_at=datetime.now(UTC).isoformat(timespec="seconds"),
        source="internet-archive",
    )
    write_manifest(raw_dir / snapshot, manifest)
    return manifest


def client() -> httpx.Client:
    return httpx.Client(headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=600)
