"""Download the CFPB bulk complaints file, but only when it has changed.

Each download is kept as-is in raw/bulk/<snapshot date>/ with a manifest that records where it came
from, when the CFPB last changed it, its size and its SHA-256. The snapshot date is the file's
Last-Modified date, so one CFPB release maps to one snapshot however often we run.
"""

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

import httpx

BULK_URL = "https://files.consumerfinance.gov/ccdb/complaints.csv.zip"
USER_AGENT = "grumble-data-platform (+https://github.com/mprathirao-stack/grumble-data-platform)"


@dataclass(frozen=True)
class Manifest:
    url: str
    last_modified: str  # HTTP date as the server sent it
    etag: str | None
    snapshot_date: str  # YYYY-MM-DD from last_modified, in UTC
    bytes: int
    sha256: str
    downloaded_at: str
    # Where the file came from: "cfpb" (the live file) or "internet-archive" (a past capture).
    source: str = "cfpb"


def snapshot_date_from_http(last_modified: str) -> str:
    """Turn an HTTP Last-Modified header into the snapshot date (UTC, YYYY-MM-DD)."""
    return parsedate_to_datetime(last_modified).astimezone(UTC).date().isoformat()


def latest_manifest(raw_dir: Path) -> Manifest | None:
    """The manifest of the newest snapshot already on disk, if any."""
    manifests = sorted(raw_dir.glob("*/manifest.json"))
    if not manifests:
        return None
    return Manifest(**json.loads(manifests[-1].read_text()))


def download(
    client: httpx.Client, url: str, target_dir: Path, expected: str | None
) -> tuple[int, str]:
    """Stream url to target_dir/complaints.csv.zip; return its size and SHA-256.

    Writes to a .part file first and renames it only when complete, so a failed download never
    looks like a finished one.
    """
    target_dir.mkdir(parents=True, exist_ok=True)
    part = target_dir / "complaints.csv.zip.part"
    digest = hashlib.sha256()
    size = 0
    with client.stream("GET", url) as response:
        response.raise_for_status()
        with part.open("wb") as out:
            for chunk in response.iter_bytes(1 << 20):
                out.write(chunk)
                digest.update(chunk)
                size += len(chunk)
    if expected is not None and int(expected) != size:
        part.unlink()
        raise RuntimeError(f"incomplete download: got {size} bytes, expected {expected}")
    part.rename(target_dir / "complaints.csv.zip")
    return size, digest.hexdigest()


def write_manifest(target_dir: Path, manifest: Manifest) -> None:
    (target_dir / "manifest.json").write_text(json.dumps(asdict(manifest), indent=2) + "\n")


class Unavailable(RuntimeError):
    """The CFPB's bulk file can't be reached: it answers 404, 410, 429 or a server error, or
    doesn't answer at all. The run can go on without it for a while (outage.py)."""


def head(client: httpx.Client, url: str) -> httpx.Response:
    """The bulk file's headers, or Unavailable if the CFPB isn't serving it."""
    try:
        response = client.head(url)
    except httpx.TransportError as error:
        raise Unavailable(f"no answer from {url} ({type(error).__name__})") from error
    if response.status_code in (404, 410, 429) or response.status_code >= 500:
        raise Unavailable(f"HTTP {response.status_code} from {url}")
    return response.raise_for_status()


def fetch(
    raw_dir: Path, url: str = BULK_URL, client: httpx.Client | None = None
) -> Manifest | None:
    """Download the bulk file if the CFPB has published a new one.

    Returns the new manifest, or None when the newest file on disk is already current.
    """
    own_client = client is None
    client = client or httpx.Client(
        headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=120
    )
    try:
        found = head(client, url)
        last_modified = found.headers["last-modified"]
        previous = latest_manifest(raw_dir)
        if previous and previous.last_modified == last_modified:
            return None

        snapshot = snapshot_date_from_http(last_modified)
        size, sha256 = download(
            client, url, raw_dir / snapshot, found.headers.get("content-length")
        )
        manifest = Manifest(
            url=url,
            last_modified=last_modified,
            etag=found.headers.get("etag"),
            snapshot_date=snapshot,
            bytes=size,
            sha256=sha256,
            downloaded_at=datetime.now(UTC).isoformat(timespec="seconds"),
        )
        write_manifest(raw_dir / snapshot, manifest)
        return manifest
    finally:
        if own_client:
            client.close()
