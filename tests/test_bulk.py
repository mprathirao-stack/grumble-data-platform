"""The bulk download only fetches new CFPB releases and records what it got."""

import hashlib
import json

import httpx
import pytest

from grumble.ingest import bulk

BODY = b"PK fake zip bytes" * 100
LAST_MODIFIED = "Wed, 09 Dec 2026 10:14:52 GMT"


def fake_cfpb(last_modified: str = LAST_MODIFIED, body: bytes = BODY, length: int | None = None):
    """A stand-in for files.consumerfinance.gov, counting the GET requests it serves."""
    calls = {"get": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        headers = {
            "last-modified": last_modified,
            "etag": '"abc"',
            "content-length": str(length if length is not None else len(body)),
        }
        if request.method == "HEAD":
            return httpx.Response(200, headers=headers)
        calls["get"] += 1
        return httpx.Response(200, headers=headers, content=body)

    return httpx.Client(transport=httpx.MockTransport(handler)), calls


def test_snapshot_date_is_the_utc_day_of_last_modified():
    assert bulk.snapshot_date_from_http("Wed, 09 Dec 2026 23:59:59 GMT") == "2026-12-09"


def test_first_fetch_downloads_and_writes_a_manifest(tmp_path):
    client, calls = fake_cfpb()
    manifest = bulk.fetch(tmp_path, client=client)

    assert manifest is not None
    assert calls["get"] == 1
    assert manifest.snapshot_date == "2026-12-09"
    assert manifest.bytes == len(BODY)
    assert manifest.sha256 == hashlib.sha256(BODY).hexdigest()
    saved = tmp_path / "2026-12-09"
    assert (saved / "complaints.csv.zip").read_bytes() == BODY
    assert json.loads((saved / "manifest.json").read_text())["sha256"] == manifest.sha256


def test_unchanged_file_is_not_downloaded_again(tmp_path):
    client, calls = fake_cfpb()
    bulk.fetch(tmp_path, client=client)
    assert bulk.fetch(tmp_path, client=client) is None
    assert calls["get"] == 1


def test_a_new_release_is_downloaded_as_a_new_snapshot(tmp_path):
    bulk.fetch(tmp_path, client=fake_cfpb()[0])
    newer, _ = fake_cfpb(last_modified="Thu, 10 Dec 2026 10:00:00 GMT")
    manifest = bulk.fetch(tmp_path, client=newer)

    assert manifest is not None and manifest.snapshot_date == "2026-12-10"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["2026-12-09", "2026-12-10"]


def test_a_short_download_is_rejected_and_leaves_nothing_behind(tmp_path):
    client, _ = fake_cfpb(length=len(BODY) + 1)
    with pytest.raises(RuntimeError, match="incomplete download"):
        bulk.fetch(tmp_path, client=client)
    assert list((tmp_path / "2026-12-09").iterdir()) == []
    assert bulk.latest_manifest(tmp_path) is None
