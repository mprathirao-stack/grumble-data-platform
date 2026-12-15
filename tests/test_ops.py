"""The daily run's bookkeeping: step log, run summary, objectives, promote and pruning."""

import json
import os
import re
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from grumble import ops

NOW = datetime(2026, 12, 11, 12, tzinfo=UTC)


def log(data: Path, run: str, step: str, error: str | None = None) -> None:
    ops.record_step(data, run, step, NOW - timedelta(minutes=10), 1.5, error)


def test_a_run_succeeds_only_when_every_step_did(tmp_path: Path):
    for step in ops.STEPS:
        log(tmp_path, "scheduled__2026-12-11T11:30:00+00:00", step)
    run = ops.summarize(tmp_path, "scheduled__2026-12-11T11:30:00+00:00", NOW)
    assert run["status"] == "succeeded"
    assert run["failed_step"] is None
    assert [s["status"] for s in run["steps"]] == ["ok"] * len(ops.STEPS)


def test_a_failed_step_names_the_run_and_later_steps_show_not_run(tmp_path: Path):
    log(tmp_path, "r1", "preflight")
    log(tmp_path, "r1", "fetch", "HTTP 503 from the CFPB")
    run = ops.summarize(tmp_path, "r1", NOW)
    assert run["status"] == "failed"
    assert run["failed_step"] == "fetch"
    assert run["steps"][1]["error"] == "HTTP 503 from the CFPB"
    assert {s["status"] for s in run["steps"][2:]} == {"not run"}


def test_a_retried_step_counts_its_last_attempt(tmp_path: Path):
    for step in ops.STEPS:
        if step == "api":
            log(tmp_path, "r1", step, "timed out")
        log(tmp_path, "r1", step)
    assert ops.summarize(tmp_path, "r1", NOW)["status"] == "succeeded"


def test_errors_on_the_public_page_never_name_local_folders():
    home = Path("/srv/someone")
    error = RuntimeError(f"traceback\nno such file: {home}/project/data/x.parquet")
    text = ops.public_error(error, [home, home / "project"])
    assert text == "no such file: …/data/x.parquet"
    assert "/srv" not in text


def test_an_http_errors_pointer_to_the_status_codes_page_is_not_shown_as_the_error():
    error = RuntimeError(
        "Client error '404 Not Found' for url 'https://files.example/complaints.csv.zip'\n"
        "For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/404"
    )
    assert ops.public_error(error, []).startswith("Client error '404 Not Found'")


def test_timed_step_logs_an_exception_then_raises_it(tmp_path: Path):
    def boom() -> int:
        raise RuntimeError("dbt build failed: 1 test")

    with pytest.raises(RuntimeError):
        ops.timed_step(tmp_path, "r1", "build", [], boom)
    assert ops.timed_step(tmp_path, None, "build", [], lambda: 0) == 0  # outside a run: no log
    lines = (tmp_path / "runs" / "r1.jsonl").read_text().splitlines()
    assert [json.loads(x)["error"] for x in lines] == ["dbt build failed: 1 test"]


def test_objectives_measure_freshness_and_the_success_rate():
    def run(days_ago: float, status: str) -> dict:
        return {"finished_at": (NOW - timedelta(days=days_ago)).isoformat(), "status": status}

    history = [run(d, "succeeded") for d in range(2, 21)] + [run(1, "failed"), run(40, "failed")]
    o = ops.objectives(history, NOW)
    assert o["freshness"]["hours_since"] == 48.0
    assert o["freshness"]["met"] is False  # yesterday's run failed: the data is two days old
    assert o["success_rate"]["runs"] == 20  # the run 40 days ago is outside the window
    assert o["success_rate"]["rate"] == 0.95
    assert o["success_rate"]["met"] is True
    empty = ops.objectives([], NOW)
    assert empty["freshness"]["met"] is False
    assert empty["success_rate"]["rate"] is None


def test_write_status_adds_a_run_to_the_history_once(tmp_path: Path):
    data, out = tmp_path / "data", tmp_path / "site"
    for step in ops.STEPS:
        log(data, "r1", step)
    ops.write_status(data, out, "r1", NOW)
    status = ops.write_status(data, out, "r1", NOW)  # repeated: still one run
    assert len(status["runs"]) == 1
    assert json.loads((out / "status.json").read_text())["runs"][0]["status"] == "succeeded"


def test_bulk_copy_is_due_every_n_days():
    assert ops.bulk_is_due(None, date(2026, 12, 11), 7)
    assert not ops.bulk_is_due("2026-12-09", date(2026, 12, 11), 7)
    assert ops.bulk_is_due("2026-12-04", date(2026, 12, 11), 7)
    assert ops.bulk_is_due("2026-12-11", date(2026, 12, 11), 0)  # 0: every day


def test_preflight_refuses_a_nearly_full_disk(tmp_path: Path):
    assert ops.preflight(tmp_path, 0) > 0
    with pytest.raises(RuntimeError, match="GB free"):
        ops.preflight(tmp_path, 1e9)


def test_promote_swaps_in_new_data_and_keeps_the_status(tmp_path: Path):
    live, staging = tmp_path / "data", tmp_path / "next"
    live.mkdir()
    (live / "site.json").write_text("old")
    (live / "status.json").write_text("status")
    with pytest.raises(RuntimeError, match="nothing to promote"):
        ops.promote(staging, live)
    staging.mkdir()
    (staging / "site.json").write_text("new")
    ops.promote(staging, live)
    assert (live / "site.json").read_text() == "new"
    assert (live / "status.json").read_text() == "status"
    assert not staging.exists()
    assert not (tmp_path / "data.old").exists()


def test_prune_keeps_the_newest_and_anything_not_yet_in_bronze(tmp_path: Path):
    raw, bronze = tmp_path / "raw", tmp_path / "bronze"
    for day in ["2026-11-01", "2026-11-08", "2026-11-15", "2026-11-22"]:
        (raw / day).mkdir(parents=True)
        (raw / day / "complaints.csv.zip").write_text("zip")
        (raw / day / "manifest.json").write_text("{}")
        if day != "2026-11-08":  # this one never reached bronze
            landed = bronze / "complaints" / f"snapshot_date={day}"
            landed.mkdir(parents=True)
            (landed / "complaints.parquet").write_text("parquet")
    removed = ops.prune_raw(raw, bronze, keep=2)
    assert [p.parent.name for p in removed] == ["2026-11-01"]
    assert (raw / "2026-11-01" / "manifest.json").exists()  # the record of the download stays
    assert (raw / "2026-11-08" / "complaints.csv.zip").exists()


def test_the_status_page_lists_every_step_of_the_daily_run_in_order():
    dag = (Path(__file__).parents[1] / "orchestration" / "dags" / "grumble_daily.py").read_text()
    in_dag = re.findall(r"""grumble\(f?["']([a-z]+)""", dag)
    # after promote; they never change the site's data
    housekeeping = {"drive", "prune", "score", "summaries", "status", "incident", "review", "brief"}
    assert [s for s in in_dag if s not in housekeeping] == ops.STEPS


def test_timed_step_records_disk_reads_writes_and_the_data_folders_size(tmp_path: Path):
    """#52: each step logs the bytes it read from and wrote to disk, and the data folder's size."""
    (tmp_path / "existing.bin").write_bytes(b"x" * 1000)

    def step() -> int:
        target = tmp_path / "written.bin"
        with target.open("wb") as f:
            f.write(b"y" * 4_000_000)
            f.flush()
            os.fsync(f.fileno())  # make the write reach the disk, so the kernel counts it
        return 0

    assert ops.timed_step(tmp_path, "r1", "build", [], step) == 0
    [line] = ops.read_run(tmp_path, "r1")
    assert line["written_bytes"] >= 4_000_000
    assert line["read_bytes"] >= 0
    # the run log itself lives in the data folder too, so the size is at least the two files
    assert line["data_bytes"] >= 4_001_000

    run = ops.summarize(tmp_path, "r1", NOW)
    build = next(s for s in run["steps"] if s["step"] == "build")
    assert build["written_bytes"] == line["written_bytes"]
    assert run["data_bytes"] == line["data_bytes"]


def test_older_runs_without_disk_numbers_still_make_valid_status_data(tmp_path: Path):
    old = {
        "run_id": "old", "started_at": "2026-12-10T11:30:00+00:00",
        "finished_at": "2026-12-10T11:40:00+00:00", "status": "succeeded", "failed_step": None,
        "steps": [{"step": s, "status": "ok", "seconds": 1.0, "error": None} for s in ops.STEPS],
    }  # fmt: skip
    history = tmp_path / "runs" / "history.jsonl"
    history.parent.mkdir(parents=True)
    history.write_text(json.dumps(old) + "\n")
    for step in ops.STEPS:
        log(tmp_path, "new", step)
    status = ops.write_status(tmp_path, tmp_path / "site", "new", NOW)
    old_run = next(r for r in status["runs"] if r["run_id"] == "old")
    assert old_run["data_bytes"] is None
    assert old_run["steps"][0]["read_bytes"] is None
