"""Experiment tracking with MLflow (#59).

Every training run is logged: the late-response model whenever `grumble late-response` runs, and
the volume forecast whenever `grumble publish` runs (every day). A run records:

- the data it was trained on: the lake commit and CFPB release behind the warehouse, the newest
  complaint date and the number of complaints;
- the code: the git commit;
- the settings (MLflow "params") and the scores (MLflow "metrics"), the model's and the baseline's
  side by side;
- files ("artifacts"): the full result, and for the late-response model the trees and the encoder,
  registered as a new version of the model `late-response`.

The log is a SQLite file and a folder in the data folder's `models/`, with no server. Browse it with
`uv run mlflow ui --backend-store-uri sqlite:///data-dev/models/mlflow.db`.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import duckdb

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")  # MLflow prints a hint on import otherwise
os.environ.setdefault("MLFLOW_ENABLE_ARTIFACTS_PROGRESS_BAR", "false")  # quiet logs

from mlflow.entities import Metric, Param
from mlflow.tracking import MlflowClient

from grumble import lake, paths

if TYPE_CHECKING:
    from grumble.late_response import Trained

LATE_RESPONSE = "late-response"  # the experiment and the registered model
FORECAST = "volume-forecast"
SCORING = "late-response-scoring"
MODEL_FILES = ("result.json", "encoder.json", "calibration.json", "reference.json", "model.txt")


def client(store: Path) -> MlflowClient:
    """The tracking store in `store`: runs in `mlflow.db`, files in `artifacts/`."""
    store.mkdir(parents=True, exist_ok=True)
    return MlflowClient(tracking_uri=f"sqlite:///{store / 'mlflow.db'}")


def experiment(mlf: MlflowClient, name: str, store: Path) -> str:
    found = mlf.get_experiment_by_name(name)
    if found is not None:
        return found.experiment_id
    return mlf.create_experiment(name, artifact_location=(store / "artifacts" / name).as_uri())


def data_version(con: duckdb.DuckDBPyConnection, data_dir: Path) -> dict[str, str]:
    """Which data a run saw: the lake commit and CFPB release, and the warehouse's complaints."""
    [(newest, count)] = con.execute(
        "select max(date_received), count(*) from gold.fct_complaints"
    ).fetchall()
    version = {"data.newest_complaint": str(newest), "data.complaints": str(count)}
    history = lake.history(data_dir)
    if history is not None:
        current = history["current_snapshot_id"]
        release = next(
            (c["release"] for c in history["commits"] if c["snapshot_id"] == current), None
        )
        version |= {"data.lake_snapshot_id": current, "data.cfpb_release": str(release)}
    return version


def code_version() -> str:
    """The git commit the code ran from, marked when files had changed since."""

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=paths.PROJECT_ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()

    try:
        commit = git("rev-parse", "--short=12", "HEAD")
        changed = git("status", "--porcelain", "--untracked-files=no")
    except OSError, subprocess.CalledProcessError:
        return "unknown"
    return f"{commit}+changes" if changed else commit


def log(mlf: MlflowClient, run_id: str, params: dict[str, Any], metrics: dict[str, float]) -> None:
    """Settings and scores in one write."""
    mlf.log_batch(
        run_id,
        metrics=[Metric(k, v, 0, 0) for k, v in metrics.items()],
        params=[Param(k, str(v)) for k, v in params.items()],
    )


def flat_scores(prefix: str, scores: dict[str, Any]) -> dict[str, float]:
    return {f"{prefix}{k}": float(v) for k, v in scores.items() if isinstance(v, int | float)}


def log_late_response(
    store: Path, trained: Trained, data: dict[str, str], params: dict[str, Any]
) -> str:
    """Log one late-response run, register its model and return the run id."""
    mlf = client(store)
    result = trained.result
    run = mlf.create_run(
        experiment(mlf, LATE_RESPONSE, store),
        run_name=f"test {result['periods']['test']['from']} to {result['periods']['test']['to']}",
        tags={**data, "code": code_version()},
    )
    run_id = run.info.run_id
    periods = {
        f"period.{name}": f"{p['from']} to {p['to']}" for name, p in result["periods"].items()
    }
    settings = {**params, **periods, "trees": result["trees"]}
    test = result["test"]
    metrics = {
        "validation_average_precision": float(result["validation_average_precision"]),
        "test_complaints": float(test["complaints"]),
        "test_late": float(test["late"]),
        **flat_scores("test_", test["model"]),
        **flat_scores("baseline_", test["baseline"]),
        "calibration_brier_before": float(result["calibration"]["brier_before"]),
        "calibration_brier_after": float(result["calibration"]["brier_after"]),
    }
    log(mlf, run_id, settings, metrics)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        (folder / "encoder.json").write_text(json.dumps(trained.encoder.state()) + "\n")
        (folder / "calibration.json").write_text(json.dumps(trained.calibration) + "\n")
        (folder / "reference.json").write_text(json.dumps(trained.reference) + "\n")
        trained.model.save_model(str(folder / "model.txt"))
        for name in MODEL_FILES:
            mlf.log_artifact(run_id, str(folder / name), artifact_path="model")
    mlf.set_terminated(run_id)
    if not mlf.search_registered_models(f"name = '{LATE_RESPONSE}'"):
        mlf.create_registered_model(
            LATE_RESPONSE,
            description="The chance a complaint's answer is late; see docs/model-card.md.",
        )
    mlf.create_model_version(
        LATE_RESPONSE, f"runs:/{run_id}/model", run_id=run_id, tags={"code": code_version()}
    )
    return run_id


def log_forecast(store: Path, result: dict[str, Any], data: dict[str, str]) -> str:
    """Log one forecast run (the daily one) and return its run id."""
    mlf = client(store)
    run = mlf.create_run(
        experiment(mlf, FORECAST, store),
        run_name=f"through {result['complete_through']}",
        tags={**data, "code": code_version()},
    )
    run_id = run.info.run_id
    keys = ("model", "baseline", "train_from", "complete_through", "horizon_days", "level")
    test = result["test"]
    metrics = {
        **{f"validation_wape.{m}": float(w) for m, w in result["validation"].items()},
        **flat_scores("test_", test["model"]),
        **flat_scores("baseline_", test["baseline"]),
    }
    log(mlf, run_id, {k: result[k] for k in keys}, metrics)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "forecast.json"
        path.write_text(json.dumps(result, indent=2) + "\n")
        mlf.log_artifact(run_id, str(path))
    mlf.set_terminated(run_id)
    return run_id


@dataclass(frozen=True)
class Registered:
    """The newest registered late-response model, as its run saved it."""

    version: int
    run_id: str
    folder: Path  # the run's model files, downloaded

    @property
    def complete(self) -> bool:
        """Whether it has every file today's scoring needs (older versions lack some)."""
        return all((self.folder / name).exists() for name in MODEL_FILES)

    def read(self, name: str) -> Any:
        return json.loads((self.folder / name).read_text())


def latest_model(store: Path, into: Path) -> Registered | None:
    """Download the newest version of `late-response` into `into`; None before the first."""
    if not (store / "mlflow.db").exists():
        return None
    mlf = client(store)
    versions = mlf.search_model_versions(f"name = '{LATE_RESPONSE}'")
    if not versions:
        return None
    newest = max(versions, key=lambda v: int(v.version))
    run_id = newest.run_id or ""
    folder = Path(mlf.download_artifacts(run_id, "model", str(into)))
    return Registered(int(newest.version), run_id, folder)


def log_scoring(store: Path, report: dict[str, Any], data: dict[str, str]) -> str:
    """Log one daily scoring: what was scored, with which model version, and the drift check."""
    mlf = client(store)
    run = mlf.create_run(
        experiment(mlf, SCORING, store),
        run_name=f"scored {report['scored_from']} to {report['scored_to']}",
        tags={**data, "code": code_version(), "model_version": str(report["model"]["version"])},
    )
    run_id = run.info.run_id
    metrics = {
        "complaints": float(report["complaints"]),
        "in_progress": float(report["in_progress"]),
        "mean_risk": float(report["mean_risk"]),
        **{f"psi.{k}": float(v["psi"]) for k, v in report["drift"].items()},
    }
    params = {"model_version": report["model"]["version"], "days": report["days"]}
    log(mlf, run_id, params, metrics)
    mlf.set_terminated(run_id)
    return run_id
