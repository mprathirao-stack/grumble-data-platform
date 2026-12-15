"""When the CFPB's bulk file is missing, runs go on without it for a while (D42)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from grumble import cli, ops, paths
from grumble.ingest import bulk, check, outage

URL = "https://files.example/complaints.csv.zip"
NOW = datetime(2026, 12, 16, 11, 31, tzinfo=UTC)


def answering(status: int | None) -> httpx.Client:
    def serve(request: httpx.Request) -> httpx.Response:
        if status is None:
            raise httpx.ConnectTimeout("timed out", request=request)
        return httpx.Response(status, headers={"last-modified": "Mon, 14 Dec 2026 04:00:00 GMT"})

    return httpx.Client(transport=httpx.MockTransport(serve))


@pytest.mark.parametrize("status", [404, 410, 429, 500, 503, None])
def test_a_missing_or_failing_bulk_file_is_unavailable(status: int | None):
    with pytest.raises(bulk.Unavailable), answering(status) as client:
        bulk.head(client, URL)


def test_other_errors_are_not_treated_as_an_outage():
    with pytest.raises(httpx.HTTPStatusError), answering(403) as client:
        bulk.head(client, URL)  # refused: a problem on our side to fix, not to wait out
    with answering(200) as client:
        assert bulk.head(client, URL).status_code == 200


def test_the_check_step_raises_unavailable_and_leaves_yesterdays_copy(tmp_path: Path):
    kept = tmp_path / "check" / "complaints" / "snapshot_date=2026-12-14" / "complaints.parquet"
    kept.parent.mkdir(parents=True)
    kept.write_bytes(b"yesterday")
    with pytest.raises(bulk.Unavailable), answering(404) as client:
        check.refresh(tmp_path / "raw", tmp_path / "bronze", tmp_path / "check", URL, client)
    assert check.current(tmp_path / "check") == kept


def test_an_outage_keeps_its_start_and_fails_only_after_the_grace_period(tmp_path: Path):
    first = outage.note(tmp_path, "HTTP 404", NOW)
    assert first["since"] == "2026-12-16T11:31:00+00:00"
    later = outage.note(tmp_path, "HTTP 503", NOW + timedelta(days=7))  # exactly 7 days: still fine
    assert (later["since"], later["error"]) == (first["since"], "HTTP 503")
    with pytest.raises(outage.TooLong, match="unavailable since 2026-12-16, more than 7 days"):
        outage.note(tmp_path, "HTTP 404", NOW + timedelta(days=7, hours=1))
    outage.clear(tmp_path)
    assert outage.current(tmp_path) is None


def test_the_grace_period_can_be_set(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("GRUMBLE_BULK_GRACE_DAYS", "1")
    outage.note(tmp_path, "HTTP 404", NOW)
    with pytest.raises(outage.TooLong):
        outage.note(tmp_path, "HTTP 404", NOW + timedelta(days=2))


@pytest.fixture
def data(tmp_path: Path, monkeypatch) -> Path:
    folder = tmp_path / "data"
    monkeypatch.setattr(paths, "DATA_DIR", folder)
    monkeypatch.setattr(paths, "RAW_BULK", folder / "raw" / "bulk")
    monkeypatch.setattr(paths, "BRONZE", folder / "bronze")
    monkeypatch.setattr(paths, "CHECK", folder / "check")
    monkeypatch.delenv("GRUMBLE_RUN_ID", raising=False)
    return folder


def test_fetch_and_check_go_on_while_the_file_is_missing_then_clear_it(
    data: Path, monkeypatch, capsys
):
    def missing(*args, **kwargs):
        raise bulk.Unavailable(f"HTTP 404 from {URL}")

    monkeypatch.setattr(bulk, "fetch", missing)
    monkeypatch.setattr(check, "refresh", missing)
    assert cli.main(["fetch"]) == 0
    assert cli.main(["check"]) == 0
    out = capsys.readouterr().out
    assert "fetch: WARNING the CFPB bulk file is unavailable (HTTP 404" in out
    assert "Runs fail if it is still missing after 7 days" in out
    assert outage.current(data) is not None

    monkeypatch.setattr(bulk, "fetch", lambda *a, **k: None)  # it answers again, unchanged
    assert cli.main(["fetch"]) == 0
    assert outage.current(data) is None


def test_after_the_grace_period_the_step_fails(data: Path, monkeypatch):
    since = datetime.now(UTC) - timedelta(days=8)
    outage.note(data, "HTTP 404", since)

    def missing(*args, **kwargs):
        raise bulk.Unavailable("HTTP 404")

    monkeypatch.setattr(bulk, "fetch", missing)
    with pytest.raises(outage.TooLong):
        cli.main(["fetch"])


def test_the_status_page_shows_an_open_outage(tmp_path: Path):
    data, out = tmp_path / "data", tmp_path / "site"
    ops.record_step(data, "r1", "fetch", NOW, 1.0, None)
    assert ops.write_status(data, out, "r1", NOW)["bulk_outage"] is None
    outage.note(data, "HTTP 404", NOW)
    shown = ops.write_status(data, out, "r1", NOW)["bulk_outage"]
    assert shown is not None and shown["error"] == "HTTP 404" and shown["grace_days"] == 7
