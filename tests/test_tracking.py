"""The experiment log (#59): what a run records, and that the logged model is the trained one."""

import json
from datetime import date
from pathlib import Path

import lightgbm as lgb
import numpy as np
from test_late_response import synthetic

from grumble import late_response as lr
from grumble import tracking


def test_a_late_response_run_records_its_data_settings_scores_and_model(tmp_path: Path):
    con = synthetic(per_day=30)  # smaller than the model's own test: only the logging is tested
    trained = lr.train_and_test(con)
    assert trained is not None
    data = tracking.data_version(con, tmp_path)  # no lake here: only the warehouse's side
    assert data["data.newest_complaint"] == "2026-06-30"
    store = tmp_path / "models"

    first = tracking.log_late_response(store, trained, data, lr.settings())
    second = tracking.log_late_response(store, trained, data, lr.settings())

    mlf = tracking.client(store)
    run = mlf.get_run(first)
    assert run.data.tags["data.complaints"] == data["data.complaints"]
    assert run.data.tags["code"]  # a commit, or "unknown" outside git
    assert run.data.params["trees"] == str(trained.result["trees"])
    assert run.data.params["period.test"] == "2026-02 to 2026-05"
    assert run.data.params["lgb.seed"] == "7"
    model = trained.result["test"]["model"]
    assert run.data.metrics["test_average_precision"] == model["average_precision"]
    assert "baseline_average_precision" in run.data.metrics
    assert run.data.metrics["validation_average_precision"] > 0

    # every run registers a new version of the same model
    versions = mlf.search_model_versions(f"name = '{tracking.LATE_RESPONSE}'")
    assert sorted((int(v.version), v.run_id) for v in versions) == [(1, first), (2, second)]

    # the logged trees and encoder give the same risks as the model that was scored
    folder = Path(mlf.download_artifacts(first, "model", str(tmp_path / "download")))
    assert json.loads((folder / "result.json").read_text()) == trained.result
    state = json.loads((folder / "encoder.json").read_text())
    assert state["codes"] == trained.encoder.codes
    test = lr.complaints(con, *lr.Periods.ending(date(2026, 5, 1)).test)
    matrix = trained.encoder.matrix(test)
    loaded = lgb.Booster(model_file=str(folder / "model.txt"))
    np.testing.assert_allclose(
        np.asarray(loaded.predict(matrix), dtype=np.float64),
        np.asarray(trained.model.predict(matrix), dtype=np.float64),
    )


def test_a_forecast_run_records_each_candidates_validation_error(tmp_path: Path):
    scores = {"mae": 120.0, "wape": 0.05, "coverage": 0.8}
    result = {
        "model": "MSTL",
        "baseline": "SeasonalNaive",
        "train_from": "2023-01-01",
        "complete_through": "2026-11-20",
        "horizon_days": 28,
        "level": 80,
        "validation": {"MSTL": 0.085, "AutoETS": 0.09, "SeasonalNaive": 0.094},
        "test": {"model": scores, "baseline": scores | {"wape": 0.054}},
    }
    store = tmp_path / "models"
    run_id = tracking.log_forecast(store, result, {"data.complaints": "10"})
    run = tracking.client(store).get_run(run_id)
    assert run.data.params["model"] == "MSTL"
    assert run.data.metrics["validation_wape.AutoETS"] == 0.09
    assert run.data.metrics["baseline_wape"] == 0.054
    assert run.info.run_name == "through 2026-11-20"
