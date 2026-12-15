"""Score new complaints with the registered late-response model, every day (#60).

The daily run's `score` step:

1. Takes the newest registered version of `late-response` from the experiment log. When there is
   none, when it was saved by an older recipe without today's files, or when a newer month's
   outcomes have become final than the model was tested on, it trains and registers a new version
   first (`late_response.train_and_test`), so the model in use is never
   more than a month behind its recipe.
2. Scores every complaint received in the last 30 days, open or closed, from what was known when it
   was sent; the risk is calibrated (the model alone is too confident at the top).
3. Checks drift: each input's spread against the training months, and the risks' spread against
   the test months, by PSI (see `drift`). A shift over 0.25 is printed as a warning and logged;
   it does not stop the run, because the scores are not published.

It writes the scores (`late_response_scores.parquet`) and a report (`scoring.json`) to the data
folder's `models/`, and logs the report to the experiment `late-response-scoring`.
"""

from __future__ import annotations

import json
import tempfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb
import lightgbm as lgb
import numpy as np
import polars as pl

from grumble import drift, tracking
from grumble import late_response as lr

DAYS = 30  # complaints received this many days back, up to the newest, are scored
SCORES = "late_response_scores.parquet"
REPORT = "scoring.json"


def tested_through(registered: tracking.Registered) -> date:
    """The first day of the last test month of a registered model."""
    year, month = registered.read("result.json")["periods"]["test"]["to"].split("-")
    return date(int(year), int(month), 1)


def score(
    con: duckdb.DuckDBPyConnection, registered: tracking.Registered
) -> tuple[pl.DataFrame, dict[str, Any]]:
    """Calibrated risks for the last DAYS days of complaints, and the drift check."""
    [(newest,)] = con.execute("select max(date_received) from gold.fct_complaints").fetchall()
    start = newest - timedelta(days=DAYS - 1)
    frame = lr.complaints(con, start, newest + timedelta(days=1), final_only=False)
    encoder = lr.Encoder.from_state(registered.read("encoder.json"))
    model = lgb.Booster(model_file=str(registered.folder / "model.txt"))
    matrix = encoder.matrix(frame)
    raw = np.asarray(model.predict(matrix), dtype=np.float64)
    risk = lr.calibrate(registered.read("calibration.json"), raw)

    current = {name: matrix[:, i] for i, name in enumerate(encoder.names)} | {"risk": risk}
    checked = drift.compare(registered.read("reference.json"), current)
    result = registered.read("result.json")
    bands = []
    for low, high in zip(lr.RISK_BANDS, lr.RISK_BANDS[1:], strict=False):
        inside = (risk >= low) & ((risk < high) if high < 1 else (risk <= high))
        bands.append({"low": low, "high": high, "complaints": int(inside.sum())})
    report = {
        "scored_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "scored_from": start.isoformat(),
        "scored_to": newest.isoformat(),
        "days": DAYS,
        "complaints": frame.height,
        "in_progress": int(frame["in_progress"].sum()),
        "mean_risk": round(float(risk.mean()), 5) if len(risk) else 0.0,
        "bands": bands,
        "model": {
            "version": registered.version,
            "run_id": registered.run_id,
            "trained_on": result["periods"]["validation"],
            "tested_on": result["periods"]["test"],
        },
        "drift": checked,
        "warnings": [
            f"{name} has drifted (PSI {v['psi']})"
            for name, v in checked.items()
            if v["level"] == "drift"
        ],
    }
    scores = frame.select("complaint_id", "date_received", "company", "in_progress").with_columns(
        risk=pl.Series(risk)
    )
    return scores, report


def run(
    con: duckdb.DuckDBPyConnection, store: Path, data_dir: Path
) -> tuple[dict[str, Any], bool] | None:
    """Retrain if due, score, check and log. Returns the report and whether a new model was
    trained; None when there is no model and too little data to train one (the sample)."""
    data = tracking.data_version(con, data_dir)
    with tempfile.TemporaryDirectory() as tmp:
        registered = tracking.latest_model(store, Path(tmp) / "current")
        last = lr.last_final_month(con)
        retrained = False
        due = (
            registered is None
            or not registered.complete
            or (last is not None and tested_through(registered) < last)
        )
        if due:
            trained = lr.train_and_test(con)
            if trained is not None:
                tracking.log_late_response(store, trained, data, lr.settings())
                registered = tracking.latest_model(store, Path(tmp) / "new")
                retrained = True
        if registered is None:
            return None
        scores, report = score(con, registered)
    store.mkdir(parents=True, exist_ok=True)
    scores.write_parquet(store / SCORES, compression="zstd")
    (store / REPORT).write_text(json.dumps(report, indent=2) + "\n")
    tracking.log_scoring(store, report, data)
    return report, retrained
