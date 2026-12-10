"""The Internet Archive backfill: list captures, pick the right ones, download each once."""

import hashlib
import json
from datetime import date

import httpx

from grumble.ingest import archive, bulk

BODY = b"PK archived zip bytes" * 50
CDX = [
    ["timestamp", "statuscode", "length"],
    ["20251209002532", "200", "1640846382"],
    ["20260815141332", "200", "1414994469"],
    ["20261022003117", "200", "356116504"],
]


def fake_archive(orig_last_modified: str | None = "Mon, 19 Oct 2026 06:01:02 GMT"):
    """A stand-in for web.archive.org: the CDX index plus captures, counting downloads."""
    calls = {"get": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/cdx/search/cdx":
            return httpx.Response(200, json=CDX)
        headers = {}
        if orig_last_modified:
            headers["x-archive-orig-last-modified"] = orig_last_modified
        if request.method == "HEAD":
            return httpx.Response(200, headers=headers)
        calls["get"] += 1
        return httpx.Response(200, headers=headers, content=BODY)

    return httpx.Client(transport=httpx.MockTransport(handler)), calls


def test_list_captures_skips_the_header_row():
    client, _ = fake_archive()
    captures = archive.list_captures(client)
    assert [c.day for c in captures] == [date(2025, 12, 9), date(2026, 8, 15), date(2026, 10, 22)]
    assert captures[0].url.startswith("https://web.archive.org/web/20251209002532id_/https://")


def test_pick_takes_the_closest_capture_once_each():
    client, _ = fake_archive()
    captures = archive.list_captures(client)
    chosen = archive.pick(captures, [date(2026, 10, 1), date(2026, 10, 30), date(2025, 1, 1)])
    assert [c.timestamp for c in chosen] == ["20251209002532", "20261022003117"]


def test_snapshot_date_is_the_cfpb_last_modified_the_archive_recorded(tmp_path):
    client, calls = fake_archive()
    capture = archive.list_captures(client)[-1]
    manifest = archive.fetch_capture(capture, tmp_path, client)
    assert manifest is not None
    # The capture is from Oct 22, but the CFPB last changed that file on Oct 19.
    assert manifest.snapshot_date == "2026-10-19"
    assert manifest.source == "internet-archive"
    assert manifest.sha256 == hashlib.sha256(BODY).hexdigest()
    saved = json.loads((tmp_path / "2026-10-19" / "manifest.json").read_text())
    assert bulk.Manifest(**saved) == manifest
    # Asking again downloads nothing.
    assert archive.fetch_capture(capture, tmp_path, client) is None
    assert calls["get"] == 1


def test_without_the_original_header_the_capture_day_is_used(tmp_path):
    client, _ = fake_archive(orig_last_modified=None)
    manifest = archive.fetch_capture(archive.list_captures(client)[0], tmp_path, client)
    assert manifest is not None and manifest.snapshot_date == "2025-12-09"
