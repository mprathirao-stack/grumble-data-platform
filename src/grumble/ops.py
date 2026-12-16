"""Operations: the daily run's log, its status page data, and the steps that keep a run safe.

Airflow decides *when* each step runs (orchestration/dags/grumble_daily.py); every step is still a
plain `grumble <step>` command, so a run can be repeated by hand. When GRUMBLE_RUN_ID is set, each
step appends one line to data/runs/<run>.jsonl; the `status` step turns those lines into
web/public/data/status.json, the public status page's data, with two service-level objectives.
"""

import json
import os
import re
import resource
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from grumble import lakehouse

# The steps of a daily run, in order. The status page lists them all, so a step that never ran
# (because an earlier one failed) shows as "not run" instead of disappearing.
STEPS = [
    "preflight",
    "fetch",
    "bronze",
    "api",
    "check",
    "enforcement",
    "fdic",
    "census",
    "build",
    "publish",
    "report",
    "promote",
]

# Service-level objectives (docs/operations.md explains each).
FRESHNESS_HOURS = 30  # the site's data comes from a run that finished at most this long ago
SUCCESS_TARGET = 0.95  # share of daily runs over the window that succeed
WINDOW_DAYS = 30
SHOW_RUNS = 30  # runs listed on the status page


def runs_dir(data_dir: Path) -> Path:
    return data_dir / "runs"


def _run_file(data_dir: Path, run_id: str) -> Path:
    # Airflow run ids look like "scheduled__2026-12-11T11:30:00+00:00": keep them file-safe.
    return runs_dir(data_dir) / (re.sub(r"[^A-Za-z0-9_.-]", "_", run_id) + ".jsonl")


def public_error(error: BaseException | str, folders: list[Path]) -> str:
    """The last line of an error, shortened, with local folders taken out: the page is public."""
    lines = [
        line
        for line in str(error).strip().splitlines()
        # httpx adds a line pointing to MDN's page on the status code; the line before says more
        if line.strip() and not line.startswith("For more information check:")
    ]
    text = lines[-1] if lines else type(error).__name__
    for folder in sorted({str(f) for f in folders}, key=len, reverse=True):
        text = text.replace(folder, "…")
    return text[:200]


DISK_BLOCK = 512  # getrusage counts disk reads and writes in 512-byte blocks


def disk_blocks() -> tuple[int, int]:
    """Blocks read from and written to disk so far by this process and the children it waited for
    (dbt runs as one). Reads served from memory are not counted: this is real disk work."""
    own, children = (
        resource.getrusage(resource.RUSAGE_SELF),
        resource.getrusage(resource.RUSAGE_CHILDREN),
    )
    return own.ru_inblock + children.ru_inblock, own.ru_oublock + children.ru_oublock


def folder_bytes(folder: Path) -> int:
    """Bytes on disk under folder (a file linked twice counts once)."""
    seen: set[tuple[int, int]] = set()
    total = 0
    for root, _, files in os.walk(folder):
        for name in files:
            try:
                st = os.lstat(os.path.join(root, name))
            except FileNotFoundError:  # removed while we walked
                continue
            if (st.st_dev, st.st_ino) not in seen:
                seen.add((st.st_dev, st.st_ino))
                total += st.st_size
    return total


def record_step(
    data_dir: Path,
    run_id: str,
    step: str,
    started: datetime,
    seconds: float,
    error: str | None,
    disk: tuple[int, int] | None = None,
) -> None:
    """Append one step's outcome to the run's log, with the bytes it read from and wrote to disk
    (disk, from disk_blocks) and the data folder's size afterwards."""
    path = _run_file(data_dir, run_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = {
        "step": step,
        "started_at": started.isoformat(timespec="seconds"),
        "seconds": round(seconds, 1),
        "ok": error is None,
        "error": error,
        "read_bytes": None if disk is None else disk[0] * DISK_BLOCK,
        "written_bytes": None if disk is None else disk[1] * DISK_BLOCK,
        "data_bytes": None,
    }
    line["data_bytes"] = folder_bytes(data_dir) + len(json.dumps(line)) + 1
    with path.open("a") as f:
        f.write(json.dumps(line) + "\n")


def timed_step(
    data_dir: Path, run_id: str | None, step: str, folders: list[Path], fn: Callable[[], int]
) -> int:
    """Run one CLI step; inside a run, log how it went (an exception is logged, then raised)."""
    if not run_id:
        return fn()
    started, t0, before = datetime.now(UTC), time.monotonic(), disk_blocks()

    def used() -> tuple[int, int]:
        after = disk_blocks()
        return after[0] - before[0], after[1] - before[1]

    try:
        code = fn()
    except BaseException as error:
        error_text = public_error(error, folders)
        record_step(data_dir, run_id, step, started, time.monotonic() - t0, error_text, used())
        raise
    failed = None if code == 0 else f"exited with code {code}"
    record_step(data_dir, run_id, step, started, time.monotonic() - t0, failed, used())
    return code


def read_run(data_dir: Path, run_id: str) -> list[dict[str, Any]]:
    """Every line of a run's log, oldest first (a retried step appears more than once)."""
    path = _run_file(data_dir, run_id)
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


def summarize(data_dir: Path, run_id: str, finished: datetime) -> dict[str, Any]:
    """One run, from its log: every step's outcome and whether the run as a whole succeeded."""
    lines = read_run(data_dir, run_id)
    latest = {line["step"]: line for line in lines}  # a retried step: its last attempt counts
    steps = []
    for name in STEPS:
        line = latest.get(name)
        if line is None:
            steps.append(
                {
                    "step": name,
                    "status": "not run",
                    "seconds": None,
                    "error": None,
                    "read_bytes": None,
                    "written_bytes": None,
                }
            )
        else:
            steps.append(
                {
                    "step": name,
                    "status": "ok" if line["ok"] else "failed",
                    "seconds": line["seconds"],
                    "error": line["error"],
                    "read_bytes": line.get("read_bytes"),
                    "written_bytes": line.get("written_bytes"),
                }
            )
    failed = next((s["step"] for s in steps if s["status"] != "ok"), None)
    started = min((line["started_at"] for line in lines), default=finished.isoformat())
    return {
        "run_id": run_id,
        "started_at": started,
        "finished_at": finished.isoformat(timespec="seconds"),
        "status": "succeeded" if failed is None else "failed",
        "failed_step": failed,
        "steps": steps,
        # the data folder's size after the last step that measured it
        "data_bytes": next(
            (x["data_bytes"] for x in reversed(lines) if x.get("data_bytes") is not None), None
        ),
    }


def objectives(history: list[dict[str, Any]], now: datetime) -> dict[str, Any]:
    """The two service-level objectives, measured over the run history."""
    since = now - timedelta(days=WINDOW_DAYS)
    window = [r for r in history if datetime.fromisoformat(r["finished_at"]) >= since]
    succeeded = [r for r in window if r["status"] == "succeeded"]
    last_good = max(
        (datetime.fromisoformat(r["finished_at"]) for r in history if r["status"] == "succeeded"),
        default=None,
    )
    age = None if last_good is None else (now - last_good).total_seconds() / 3600
    rate = len(succeeded) / len(window) if window else None
    return {
        "freshness": {
            "target_hours": FRESHNESS_HOURS,
            "last_success_at": None if last_good is None else last_good.isoformat(),
            "hours_since": None if age is None else round(age, 1),
            "met": age is not None and age <= FRESHNESS_HOURS,
        },
        "success_rate": {
            "target": SUCCESS_TARGET,
            "window_days": WINDOW_DAYS,
            "runs": len(window),
            "succeeded": len(succeeded),
            "rate": None if rate is None else round(rate, 4),
            "met": rate is not None and rate >= SUCCESS_TARGET,
        },
    }


def _with_disk_fields(run: dict[str, Any]) -> dict[str, Any]:
    """Runs logged before disk use was recorded (#52) get explicit nulls, so every run in the
    status data has the same shape."""
    run.setdefault("data_bytes", None)
    for step in run["steps"]:
        step.setdefault("read_bytes", None)
        step.setdefault("written_bytes", None)
    return run


def incident_file(data_dir: Path, run_id: str) -> Path:
    """Where a failed run's incident draft is kept (grumble incident, #77)."""
    return _run_file(data_dir, run_id).with_suffix(".incident.json")


def _history(data_dir: Path) -> list[dict[str, Any]]:
    history_file = runs_dir(data_dir) / "history.jsonl"
    if not history_file.exists():
        return []
    return [_with_disk_fields(json.loads(x)) for x in history_file.read_text().splitlines()]


def write_status(data_dir: Path, out_dir: Path, run_id: str, now: datetime) -> dict[str, Any]:
    """Close a run: add it to the history (once) and write status.json for the site."""
    run = summarize(data_dir, run_id, now)
    history = [r for r in _history(data_dir) if r["run_id"] != run_id] + [run]
    history_file = runs_dir(data_dir) / "history.jsonl"
    history_file.parent.mkdir(parents=True, exist_ok=True)
    history_file.write_text("".join(json.dumps(r) + "\n" for r in history))
    return render_status(data_dir, out_dir, now)


def render_status(data_dir: Path, out_dir: Path, now: datetime) -> dict[str, Any]:
    """Write status.json from the run history, each failed run with its incident draft if one
    was written (a draft by an AI model, #77), as it stands after a person's decision on the
    approval desk (#129): `person` is what they decided. A draft they sent back is left out."""
    from grumble import desk

    history = _history(data_dir)
    on_desk = {d["id"]: d for d in desk.drafts(data_dir)}
    runs = []
    for run in list(reversed(history))[:SHOW_RUNS]:
        drafted = incident_file(data_dir, run["run_id"])
        shown = None
        if run["status"] == "failed" and drafted.exists():
            on = on_desk.get(desk.incident_id(drafted))
            state = on["state"] if on else desk.WAITING
            person = None
            if on and state in (desk.APPROVED, desk.CHANGED):
                # their wording only when they changed it; their reason stays on the desk
                text = f"{on['title']}\n{on['text']}" if state == desk.CHANGED else None
                person = {"decision": state, "text": text}
            if state != desk.SENT_BACK:
                shown = {**json.loads(drafted.read_text()), "person": person}
        runs.append({**run, "incident": shown})
    from grumble.ingest import outage

    status = {
        "generated_at": now.isoformat(timespec="seconds"),
        "objectives": objectives(history, now),
        # the CFPB's bulk file is missing and runs are going on without it (D42); null otherwise
        "bulk_outage": outage.current(data_dir),
        "runs": runs,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "status.json").write_text(json.dumps(status, indent=1) + "\n")
    return status


def preflight(data_dir: Path, min_free_gb: float) -> float:
    """Refuse to start a run when the data folder's disk is nearly full. Returns free GB."""
    data_dir.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(data_dir).free / 1e9
    if free < min_free_gb:
        raise RuntimeError(
            f"only {free:.1f} GB free on the data disk (need {min_free_gb:g} GB): not starting"
        )
    return free


def bulk_is_due(newest_snapshot: str | None, today: date, every_days: int) -> bool:
    """The bulk file is fetched every N days: a full copy is about 1 GB on disk once built."""
    if newest_snapshot is None:
        return True
    return (today - date.fromisoformat(newest_snapshot)).days >= every_days


def dbt_build(project_dir: Path, target: Path, data_dir: Path, check_copy: bool = False) -> None:
    """dbt build (every model and test), then the docs into a separate folder so the build's
    run_results.json, which the site reports, is never overwritten. dbt reads and writes data_dir.
    check_copy: the same-day copy in data/check exists, so the current state of every complaint
    (the headline numbers, the API reconciliation) comes from it, not the lake's newest copy."""
    dbt = Path(sys.executable).parent / "dbt"
    common = ["--project-dir", str(project_dir), "--profiles-dir", str(project_dir)]
    if check_copy:
        common += ["--vars", "{check_copy: true}"]
    for args in (
        ["build", *common, "--target-path", str(target)],
        ["docs", "generate", *common, "--static", "--target-path", str(target / "docs")],
    ):
        result = subprocess.run(
            [str(dbt), *args],
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, **lakehouse.dbt_env(), "CFPB_DATA_DIR": str(data_dir)},
        )
        if result.returncode != 0:
            failures = [x for x in result.stdout.splitlines() if "ERROR" in x or "FAIL" in x]
            raise RuntimeError(f"dbt {args[0]} failed: {(failures or ['no detail'])[-1].strip()}")


def promote(staging: Path, live: Path) -> None:
    """Swap freshly built site data into place in one step, so a deploy never ships a mix of
    today's files and yesterday's. The live status.json and reviews.json are carried over."""
    if not (staging / "site.json").exists():
        raise RuntimeError("nothing to promote: the staging folder has no site.json")
    for name in ("status.json", "reviews.json"):  # written after this step, from the run's history
        if (live / name).exists():
            shutil.copy2(live / name, staging / name)
    old = live.with_name(live.name + ".old")
    if old.exists():
        shutil.rmtree(old)
    if live.exists():
        live.rename(old)
    staging.rename(live)
    if old.exists():
        shutil.rmtree(old)


def prune_raw(raw_dir: Path, bronze_dir: Path, keep: int) -> list[Path]:
    """Delete downloaded zips beyond the newest `keep`, but only those already landed in bronze
    (bronze keeps every row and column of the file, as text). Returns what was removed."""
    snapshots = sorted(p for p in raw_dir.iterdir() if p.is_dir()) if raw_dir.exists() else []
    removed = []
    for folder in snapshots[:-keep] if keep > 0 else snapshots:
        landed = bronze_dir / "complaints" / f"snapshot_date={folder.name}" / "complaints.parquet"
        if landed.exists():
            for z in folder.glob("*.zip"):
                z.unlink()
                removed.append(z)
    return removed
