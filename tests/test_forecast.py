"""The daily-volume forecast (#41), on a synthetic series with a weekly pattern."""

from datetime import date, timedelta

import numpy as np
import polars as pl
import pytest

from grumble import forecast

WEEKDAY = [30, 33, 33, 32, 31, 16, 7]  # thousands, Monday first


def synthetic(days: int, end: date = date(2026, 12, 14)) -> pl.DataFrame:
    rng = np.random.default_rng(7)
    dates = [end - timedelta(days=days - 1 - i) for i in range(days)]
    y = [WEEKDAY[d.weekday()] * 1000 * (1 + rng.normal(0, 0.03)) for d in dates]
    return forecast.fill_gaps(pl.DataFrame({"ds": dates, "y": y}))


@pytest.fixture
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    """Four starting points per half-year instead of 26, so the test runs in seconds."""
    monkeypatch.setattr(forecast, "WINDOWS", 4)


def test_a_missing_day_takes_the_same_weekday_a_week_before():
    counts = pl.DataFrame(
        {
            "ds": [date(2026, 1, 1) + timedelta(days=i) for i in range(10) if i != 8],
            "y": [float(i) for i in range(10) if i != 8],
        }
    )
    filled = forecast.fill_gaps(counts)
    assert filled.height == 10
    gap = filled.filter(pl.col("gap"))
    assert gap["ds"].to_list() == [date(2026, 1, 9)]
    assert gap["y"].to_list() == [1.0]  # January 2, a week before


def test_too_little_history_gives_no_forecast():
    assert forecast.run_on(synthetic(400)) is None
    assert forecast.run_on(forecast.fill_gaps(pl.DataFrame({"ds": [], "y": []}))) is None


@pytest.mark.usefixtures("quick")
def test_the_forecast_starts_after_the_last_complete_day_and_is_scored_against_the_baseline():
    result = forecast.run_on(synthetic(1300))
    assert result is not None
    complete = date.fromisoformat(result["complete_through"])
    assert complete == date(2026, 12, 14) - timedelta(days=forecast.COMPLETE_AFTER)
    ahead = result["forecast"]
    assert len(ahead) == forecast.HORIZON
    assert ahead[0]["date"] == (complete + timedelta(days=1)).isoformat()
    assert all(f["low"] <= f["complaints"] <= f["high"] for f in ahead)
    # the weekly pattern is learned: a forecast Sunday is far below a forecast Tuesday
    by_day = {date.fromisoformat(f["date"]).weekday(): f["complaints"] for f in ahead}
    assert by_day[6] < by_day[1] / 3
    # recent days after the cut-off are marked as still filling
    recent = result["recent"]
    assert [r["complete"] for r in recent].count(False) == forecast.COMPLETE_AFTER
    assert result["model"] in result["validation"]
    for scores in (result["test"]["model"], result["test"]["baseline"]):
        assert 0 < scores["wape"] < 0.2
        assert 0 <= scores["coverage"] <= 1


@pytest.mark.usefixtures("quick")
def test_validation_and_test_score_different_days():
    series = synthetic(1300)
    half_year = forecast.WINDOWS * 7
    cut = series.height - (half_year + forecast.HORIZON - 7)
    validation = forecast.backtest(series.head(cut))
    test = forecast.backtest(series)
    assert validation["ds"].sort()[-1] < test["ds"].sort()[0]
