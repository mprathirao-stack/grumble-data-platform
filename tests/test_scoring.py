"""Daily scoring (#60): retrain when due, score the last 30 days, check drift."""

import json
from pathlib import Path

import numpy as np
import polars as pl
from test_late_response import synthetic

from grumble import late_response as lr
from grumble import scoring, tracking


def test_the_first_run_trains_and_later_runs_reuse_the_registered_model(tmp_path: Path):
    con = synthetic(per_day=30)
    store = tmp_path / "models"

    first = scoring.run(con, store, tmp_path)
    assert first is not None
    report, retrained = first
    assert retrained
    assert report["model"]["version"] == 1
    assert report["model"]["tested_on"] == {"from": "2026-02", "to": "2026-05"}
    # 18 months from January 2025: the newest complaint is June 30, 2026
    assert (report["scored_from"], report["scored_to"]) == ("2026-06-01", "2026-06-30")
    assert report["complaints"] == 30 * 30
    assert 0 < report["in_progress"] < report["complaints"]  # June is half in progress
    assert sum(b["complaints"] for b in report["bands"]) == report["complaints"]
    # with only two companies, Ada's recent rate crossing 0.5% moves 80% of the rows at once
    drifted = [k for k, v in report["drift"].items() if v["level"] == "drift"]
    assert len(report["warnings"]) == len(drifted)
    assert report["drift"]["company"]["level"] == "stable"

    scores = pl.read_parquet(store / scoring.SCORES)
    assert scores.height == report["complaints"]
    assert scores["risk"].is_between(0, 1).all()
    # Rex Servicing is behind: its complaints carry far more risk than Ada Lending's
    by_company = dict(scores.group_by("company").agg(pl.col("risk").mean()).iter_rows())
    assert by_company["Rex Servicing"] > 10 * by_company["Ada Lending"]
    assert json.loads((store / scoring.REPORT).read_text()) == report

    again = scoring.run(con, store, tmp_path)
    assert again is not None
    assert again[1] is False
    assert again[0]["model"]["version"] == 1


def test_a_registered_model_tested_on_older_months_is_replaced(tmp_path: Path):
    store = tmp_path / "models"
    older = synthetic(months=16, per_day=30)
    first = scoring.run(older, store, tmp_path)
    assert first is not None
    assert first[0]["model"]["tested_on"]["to"] == "2026-03"
    newer = scoring.run(synthetic(per_day=30), store, tmp_path)
    assert newer is not None
    assert newer[1] is True
    assert newer[0]["model"]["version"] == 2


def test_inputs_unlike_the_training_months_are_reported_as_drift(tmp_path: Path):
    con = synthetic(per_day=30)
    store = tmp_path / "models"
    assert scoring.run(con, store, tmp_path) is not None
    registered = tracking.latest_model(store, tmp_path / "download")
    assert registered is not None
    # pretend the training months had no Rex Servicing complaints at all
    reference = registered.read("reference.json")
    codes = registered.read("encoder.json")["codes"]["company"]
    shares = np.zeros(len(reference["company"]["shares"]))
    shares[codes["Ada Lending"]] = 1.0
    reference["company"]["shares"] = shares.tolist()
    (registered.folder / "reference.json").write_text(json.dumps(reference))

    _, report = scoring.score(con, registered)
    assert report["drift"]["company"]["level"] == "drift"
    assert f"company has drifted (PSI {report['drift']['company']['psi']})" in report["warnings"]


def test_the_calibration_is_monotone_and_kept_between_0_and_1():
    risk = np.array([0.1, 0.2, 0.3, 0.4, 0.9, 0.95])
    late = np.array([0, 0, 1, 0, 1, 1])
    calibration = lr.fit_calibration(late, risk)
    out = lr.calibrate(calibration, np.array([0.0, 0.15, 0.35, 0.99, 1.0]))
    assert (np.diff(out) >= 0).all()
    assert out.min() >= 0
    assert out.max() <= 1
