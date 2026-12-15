"""Airflow emits OpenLineage events for Grumble's kind of task (#67).

Every step of the daily DAG is a BashOperator running `grumble <step>`. With the OpenLineage
provider installed and a transport configured, Airflow sends a START and a COMPLETE event for each
task and for the DAG run. This runs a one-task DAG of the same kind in a throwaway Airflow home
(never the service's) with events going to a file, and reads them back. With no transport
configured the provider stays off, which is how the daily run is today.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

PROBE = """
from datetime import datetime

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Asset

with DAG("lineage_probe", start_date=datetime(2026, 12, 1), schedule=None):
    BashOperator(
        task_id="bronze",
        bash_command="true",
        inlets=[Asset("file:///grumble/raw/bulk")],
        outlets=[Asset("file:///grumble/bronze/complaints")],
    )
"""


def airflow(args: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    command = [str(Path(sys.executable).parent / "airflow"), *args]
    return subprocess.run(command, env=env, capture_output=True, text=True, check=False)


def test_a_bash_task_emits_start_and_complete_events(tmp_path: Path):
    dags = tmp_path / "dags"
    dags.mkdir()
    (dags / "probe.py").write_text(PROBE)
    events = tmp_path / "events.jsonl"
    env = {
        **os.environ,
        "AIRFLOW_HOME": str(tmp_path / "home"),  # a throwaway home: never the service's database
        "AIRFLOW__CORE__DAGS_FOLDER": str(dags),
        "AIRFLOW__CORE__LOAD_EXAMPLES": "False",
        "AIRFLOW__OPENLINEAGE__NAMESPACE": "grumble",
        "AIRFLOW__OPENLINEAGE__TRANSPORT": json.dumps(
            {"type": "file", "log_file_path": str(events), "append": True}
        ),
    }
    for args in (["db", "migrate"], ["dags", "reserialize"], ["dags", "test", "lineage_probe"]):
        done = airflow(args, env)
        assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-2000:]

    found = [json.loads(line) for line in events.read_text().splitlines()]
    seen = {(e["eventType"], e["job"]["name"]) for e in found}
    assert ("START", "lineage_probe.bronze") in seen
    assert ("COMPLETE", "lineage_probe.bronze") in seen
    assert ("COMPLETE", "lineage_probe") in seen
    task = next(e for e in found if e["job"]["name"] == "lineage_probe.bronze")
    assert task["job"]["namespace"] == "grumble"
    assert [d["name"] for d in task["inputs"]] == ["/grumble/raw/bulk"]
    assert [d["name"] for d in task["outputs"]] == ["/grumble/bronze/complaints"]
