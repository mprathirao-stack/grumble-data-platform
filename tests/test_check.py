"""The same-day check copy: one Parquet file of today's bulk file, never more, never a zip."""

import io
import zipfile
from pathlib import Path

import duckdb
import httpx

from grumble.ingest import check
from grumble.sample import TODAY, land

MONDAY = "Mon, 14 Dec 2026 10:14:52 GMT"
TUESDAY = "Tue, 15 Dec 2026 10:20:00 GMT"


def zipped(csv: Path) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.write(csv, "complaints.csv")
    return buffer.getvalue()


def fake_cfpb(last_modified: str) -> tuple[httpx.Client, dict[str, int]]:
    body, calls = zipped(TODAY), {"get": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        headers = {"last-modified": last_modified, "content-length": str(len(body))}
        if request.method == "HEAD":
            return httpx.Response(200, headers=headers)
        calls["get"] += 1
        return httpx.Response(200, headers=headers, content=body)

    return httpx.Client(transport=httpx.MockTransport(handler)), calls


def rows(path: Path) -> int:
    with duckdb.connect() as con:
        return con.execute("select count(*) from read_parquet(?)", [str(path)]).fetchall()[0][0]


def test_downloads_once_a_day_keeps_only_parquet_and_replaces_yesterday(tmp_path: Path):
    raw, bronze_dir, check_dir = tmp_path / "raw", tmp_path / "bronze", tmp_path / "check"
    client, calls = fake_cfpb(MONDAY)
    first = check.refresh(raw, bronze_dir, check_dir, url="https://cfpb.test/c.zip", client=client)
    assert first.how == "downloaded"
    assert first.snapshot_date == "2026-12-14"
    assert rows(first.path) > 0
    assert not list(check_dir.rglob("*.zip"))  # the download is deleted

    again = check.refresh(raw, bronze_dir, check_dir, url="https://cfpb.test/c.zip", client=client)
    assert again.how == "already current"
    assert calls["get"] == 1

    client, _ = fake_cfpb(TUESDAY)
    tuesday = check.refresh(
        raw, bronze_dir, check_dir, url="https://cfpb.test/c.zip", client=client
    )
    assert tuesday.snapshot_date == "2026-12-15"
    assert [p.parent.name for p in check_dir.glob("complaints/*/complaints.parquet")] == [
        "snapshot_date=2026-12-15"
    ]
    assert check.current(check_dir) == tuesday.path


def test_on_a_weekly_copy_day_the_lake_copy_is_reused_not_downloaded(tmp_path: Path):
    data = tmp_path / "data"
    land(data, TODAY, "2026-12-09")  # the sample's manifest says Wed, 09 Dec 2026 10:14:52 GMT
    client, calls = fake_cfpb("Wed, 09 Dec 2026 10:14:52 GMT")
    copy = check.refresh(
        data / "raw" / "bulk",
        data / "bronze",
        data / "check",
        url="https://cfpb.test/c.zip",
        client=client,
    )
    assert copy.how == "reused the lake's copy"
    assert calls["get"] == 0
    assert rows(copy.path) == rows(
        data / "bronze/complaints/snapshot_date=2026-12-09/complaints.parquet"
    )
