"""The morning brief: only what needs attention, and nothing on a quiet day."""

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest

from grumble import brief, desk, ops

NOW = datetime(2026, 12, 15, 12, 30, tzinfo=UTC)
THROUGH = date(2026, 11, 23)  # the last complete day


def forecast(outside: int = 0, through: date = THROUGH) -> dict[str, Any]:
    """28 forecast days after `through`, and the last 10 complete days, `outside` of them high."""
    days = [through - timedelta(days=n) for n in range(9, -1, -1)]
    return {
        "complete_through": through.isoformat(),
        "recent": [
            {
                "date": d.isoformat(),
                "complaints": 500 if n >= 10 - outside else 100,
                "complete": True,
            }
            for n, d in enumerate(days)
        ]
        + [{"date": (through + timedelta(days=1)).isoformat(), "complaints": 9, "complete": False}],
        "forecast": [
            {"date": (through + timedelta(days=n)).isoformat(), "low": 90, "high": 110}
            for n in range(1, 29)
        ],
    }


@pytest.fixture
def quiet(tmp_path: Path) -> Path:
    """A good run today, and a week-old saved forecast the new complete days fit."""
    for step in ops.STEPS:
        ops.record_step(tmp_path, "good", step, NOW - timedelta(minutes=30), 1.0, None)
    ops.write_status(tmp_path, tmp_path / "site", "good", NOW - timedelta(minutes=20))
    brief.save_forecast(tmp_path, forecast(through=THROUGH - timedelta(days=7)))
    site(tmp_path, forecast())
    return tmp_path


def site(data: Path, made: dict[str, Any] | None) -> None:
    (data / "site" / "site.json").write_text(json.dumps({"forecast": made}))


def made(data: Path, now: datetime = NOW, url: str | None = None) -> dict[str, Any]:
    return brief.build(data, data / "site", now, url)


def texts(data: Path, **more: Any) -> str:
    return "\n".join(i["text"] for i in made(data, **more)["items"])


def test_a_quiet_day_says_nothing_needs_attention(quiet: Path):
    brief.save(quiet, made(quiet))
    assert made(quiet)["notes"] == []
    assert brief.text(quiet, NOW).splitlines()[1:] == ["Nothing needs attention."]


def test_a_failed_run_and_old_data_are_listed(quiet: Path):
    later = NOW + timedelta(days=2)
    ops.record_step(quiet, "bad", "preflight", later, 1.0, "RuntimeError: disk full")
    ops.write_status(quiet, quiet / "site", "bad", later)
    found = texts(quiet, now=later)
    assert "failed at the preflight step" in found and "48 hours old; the limit is 30" in found


@pytest.mark.parametrize(("days", "listed"), [(1, False), (3, False), (4, True), (7, True)])
def test_counts_are_listed_only_when_most_of_the_week_is_outside(quiet: Path, days, listed):
    site(quiet, forecast(outside=days))
    assert ("outside their forecast range" in texts(quiet)) is listed


def test_a_day_is_compared_with_a_forecast_made_before_it(quiet: Path):
    # a newer forecast, made after the days it is asked about, must not be used for them
    site(quiet, forecast(outside=4))
    made(quiet)  # saves today's forecast
    assert len(brief.outside(quiet, forecast(outside=4)) or []) == 4


def test_until_enough_forecasts_are_saved_the_brief_says_it_did_not_check(quiet: Path):
    for path in (quiet / "brief" / "forecasts").iterdir():
        path.unlink()
    found = made(quiet)
    assert found["items"] == [] and "too few forecasts" in found["notes"][0]


def test_a_saved_forecast_is_never_replaced(quiet: Path):
    later = forecast()
    later["forecast"][0]["high"] = 999
    made(quiet)
    brief.save_forecast(quiet, later)
    saved = (quiet / "brief" / "forecasts" / f"{THROUGH}.json").read_text()
    assert "999" not in saved


def test_drafts_waiting_and_a_held_review_are_listed(quiet: Path):
    desk.add(quiet, "issue", "issue-1", "t", "x", [], "m", NOW)
    (quiet / "reviews").mkdir()
    held = {"status": "held", "week_start": "2026-12-07", "written_at": NOW.isoformat()}
    (quiet / "reviews" / "2026-12-07.json").write_text(json.dumps(held))
    found = texts(quiet)
    assert "1 draft is waiting" in found and "2026-12-07 was held back" in found


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ({"generated_at": "2026-12-14T11:50:00+00:00"}, "behind"),
        ({"generated_at": "2026-12-15T12:10:00+00:00"}, ""),
        (None, "couldn't be read"),
    ],
)
def test_the_live_site_is_checked_after_a_deploy(quiet: Path, monkeypatch, reply, expected):
    def get(url: str, **_: Any) -> httpx.Response:
        request = httpx.Request("GET", url)
        return httpx.Response(200 if reply else 503, json=reply or {}, request=request)

    monkeypatch.setattr(brief.httpx, "get", get)
    found = texts(quiet, url="https://site.test")
    assert expected in found if expected else found == ""


def test_an_old_brief_says_it_is_old(quiet: Path):
    brief.save(quiet, made(quiet))
    assert "48 hours old" in brief.text(quiet, NOW + timedelta(days=2))


def test_data_published_before_the_site_had_a_forecast_is_not_an_error(quiet: Path):
    (quiet / "site" / "site.json").write_text("{}")  # a failed run keeps the older files
    assert "there is no forecast" in made(quiet)["notes"][0]


def test_a_step_that_failed_after_the_data_was_published_is_listed(quiet: Path):
    ops.record_step(quiet, "good", "drive", NOW, 1.0, "RuntimeError: no sign-in")
    assert "a later step failed: drive" in texts(quiet)
    ops.record_step(quiet, "good", "drive", NOW, 1.0, None)  # the retry worked
    assert texts(quiet) == ""
