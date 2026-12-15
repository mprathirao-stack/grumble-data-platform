"""A forecast of daily complaint volume, tested against a naive baseline (#41).

Complaints reach the data days or weeks after they are filed, so a recent day's count is still
growing. Comparing older snapshots with today's data shows a day is 98% to 100% complete 21 days
after filing, so the forecast treats days older than that as complete. It starts the day after the
last complete day: its first three weeks estimate what the recent, still-filling days will end up
at, and the last week looks ahead.

Three candidates are tried, all from statsforecast:

- the baseline: each day is the same weekday a week before (seasonal naive);
- AutoETS: exponential smoothing with a weekly pattern;
- MSTL: weekly and yearly patterns taken out, the rest forecast with exponential smoothing.

Each is tested the same way: forecasts from 26 weekly starting points, each scored on the days that
follow. The model is chosen on the half-year before the most recent one (validation), and the
choice and the baseline are then scored on the most recent half-year (test), which plays no part
in the choice. The test scores are the ones to quote.
"""

from datetime import date, timedelta
from typing import Any

import numpy as np
import polars as pl
from statsforecast import StatsForecast
from statsforecast.models import MSTL, AutoETS, SeasonalNaive

from grumble.metrics import SemanticLayer

COMPLETE_AFTER = 21  # days after filing when a day's count is final (98-100% in every snapshot)
HORIZON = 28  # days forecast from the last complete day: the 21 still filling, and a week ahead
WINDOWS = 26  # weekly starting points in each half-year
TRAIN_FROM = date(2023, 1, 1)  # nearly four years: two full years for the yearly pattern, and
# after a day in May 2022 with no complaints at all (an outage in the source)
LEVEL = 80  # the range published around the forecast, in percent
BASELINE = "SeasonalNaive"
RECENT_DAYS = 120  # days of actual counts published beside the forecast


def candidates() -> list[Any]:
    return [
        SeasonalNaive(season_length=7),
        AutoETS(season_length=7),
        MSTL(season_length=[7, 365], trend_forecaster=AutoETS(model="ZZN")),
    ]


def daily(layer: SemanticLayer) -> pl.DataFrame:
    """Complaints per filing day, every day present (gap days filled from the week before)."""
    rows = layer.rows(["complaints"], ["metric_time__day"], ["metric_time__day"])
    return fill_gaps(
        pl.DataFrame(
            {
                "ds": [r["metric_time__day"].date() for r in rows],
                "y": [float(r["complaints"]) for r in rows],
            },
            schema={"ds": pl.Date, "y": pl.Float64},
        )
    )


def fill_gaps(counts: pl.DataFrame) -> pl.DataFrame:
    """Every day from the first to the last; a day with no complaints at all (an outage in the
    source) takes the count of the same weekday a week before, and is marked as a gap."""
    counts = counts.sort("ds")
    dates: list[date] = counts["ds"].to_list()
    if not dates:
        return counts.with_columns(gap=pl.lit(False))
    days = pl.DataFrame({"ds": pl.date_range(dates[0], dates[-1], "1d", eager=True)})
    return (
        days.join(counts, on="ds", how="left")
        .with_columns(gap=pl.col("y").is_null())
        .with_columns(y=pl.col("y").fill_null(pl.col("y").shift(7)))
    )


def scores(cv: pl.DataFrame, model: str) -> dict[str, float]:
    """Errors of one model across a backtest, as complaints per day and as a share of the volume."""
    y = cv["y"].to_numpy()
    error = np.abs(cv[model].to_numpy() - y)
    low, high = cv[f"{model}-lo-{LEVEL}"].to_numpy(), cv[f"{model}-hi-{LEVEL}"].to_numpy()
    h = cv["h"].to_numpy()

    def wape(keep: np.ndarray) -> float:
        return round(float(error[keep].sum() / y[keep].sum()), 4)

    return {
        "mae": round(float(error.mean()), 1),
        "wape": wape(h > 0),
        "coverage": round(float(((y >= low) & (y <= high)).mean()), 3),
        "wape_day_1": wape(h == 1),
        "wape_day_7": wape(h == 7),
        "wape_day_28": wape(h == HORIZON),
    }


def backtest(series: pl.DataFrame) -> pl.DataFrame:
    """Forecasts from WINDOWS weekly starting points, each HORIZON days ahead, ending with the
    series; `h` is how many days ahead each forecast was."""
    sf = StatsForecast(models=candidates(), freq="1d", n_jobs=1)
    cv = sf.cross_validation(
        df=series.select("ds", "y").with_columns(unique_id=pl.lit("all")),
        h=HORIZON,
        step_size=7,
        n_windows=WINDOWS,
        level=[LEVEL],
    )
    if not isinstance(cv, pl.DataFrame):
        raise TypeError(f"statsforecast returned {type(cv).__name__}, expected a Polars frame")
    return cv.with_columns(h=(pl.col("ds") - pl.col("cutoff")).dt.total_days())


def model_names(cv: pl.DataFrame) -> list[str]:
    return [
        c for c in cv.columns if c not in ("unique_id", "ds", "cutoff", "y", "h") and "-" not in c
    ]


def run(layer: SemanticLayer) -> dict[str, Any] | None:
    """The forecast and its test scores, or None when there is too little history (the sample)."""
    return run_on(daily(layer))


def run_on(days: pl.DataFrame) -> dict[str, Any] | None:
    """The forecast from complaints per filing day (`ds`, `y`, `gap`, every day present)."""
    if days.is_empty():
        return None
    last: date = days["ds"][-1]
    complete_through = last - timedelta(days=COMPLETE_AFTER)
    series = days.filter((pl.col("ds") >= TRAIN_FROM) & (pl.col("ds") <= complete_through))
    half_year = WINDOWS * 7
    if series.height < 2 * 365 + 2 * half_year + HORIZON:
        return None

    # validation ends the day before the test half-year's first scored day, so no day is in both
    validation = backtest(series.head(series.height - (half_year + HORIZON - 7)))
    chosen = min(model_names(validation), key=lambda m: scores(validation, m)["wape"])
    test = backtest(series)

    fitted = StatsForecast(models=candidates(), freq="1d", n_jobs=1).forecast(
        df=series.select("ds", "y").with_columns(unique_id=pl.lit("all")), h=HORIZON, level=[LEVEL]
    )
    if not isinstance(fitted, pl.DataFrame):
        raise TypeError(f"statsforecast returned {type(fitted).__name__}, expected a Polars frame")
    ahead = fitted
    recent = days.filter(pl.col("ds") > last - timedelta(days=RECENT_DAYS))
    return {
        "complete_after_days": COMPLETE_AFTER,
        "complete_through": complete_through.isoformat(),
        "train_from": TRAIN_FROM.isoformat(),
        "horizon_days": HORIZON,
        "level": LEVEL,
        "model": chosen,
        "baseline": BASELINE,
        "gap_days": int(series["gap"].sum()),
        "validation": {m: scores(validation, m)["wape"] for m in model_names(validation)},
        "test": {
            "from": test["ds"].sort()[0].isoformat(),
            "to": test["ds"].sort()[-1].isoformat(),
            "starts": WINDOWS,
            "model": scores(test, chosen),
            "baseline": scores(test, BASELINE),
        },
        "recent": [
            {"date": d.isoformat(), "complaints": int(y), "complete": d <= complete_through}
            for d, y in recent.select("ds", "y").iter_rows()
        ],
        "forecast": [
            {
                "date": d.isoformat(),
                "complaints": round(float(mean)),
                "low": round(float(np.maximum(lo, 0))),
                "high": round(float(hi)),
            }
            for d, mean, lo, hi in ahead.select(
                "ds", chosen, f"{chosen}-lo-{LEVEL}", f"{chosen}-hi-{LEVEL}"
            ).iter_rows()
        ],
    }
