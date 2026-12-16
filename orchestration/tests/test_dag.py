"""The DAG loads in Airflow and runs the pipeline's steps in the right order."""

from itertools import pairwise
from pathlib import Path

import pytest
from airflow.dag_processing.dagbag import DagBag

DAGS = Path(__file__).resolve().parents[1] / "dags"


@pytest.fixture(scope="module")
def dag():
    bag = DagBag(dag_folder=str(DAGS))
    assert bag.import_errors == {}
    return bag.dags["grumble_daily"]  # parsed from the file; no database needed


def downstream(dag, task_id: str) -> set[str]:
    return set(dag.get_task(task_id).downstream_task_ids)


def test_the_steps_run_in_pipeline_order(dag):
    order = [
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
    for before, after in pairwise(order):
        assert downstream(dag, before) == {after}
    assert downstream(dag, "promote") == {"drive", "score", "summaries", "status"}
    assert downstream(dag, "score") == set()  # a leaf: a failure marks the run failed
    assert downstream(dag, "summaries") == set()
    assert downstream(dag, "drive") == {"prune"}
    assert downstream(dag, "status") == {"incident"}
    assert downstream(dag, "incident") == {"review"}
    assert downstream(dag, "review") == {"deploy"}
    assert downstream(dag, "deploy") == {"deployed", "brief"}
    assert downstream(dag, "deployed") == downstream(dag, "brief") == set()


def test_status_and_deploy_run_even_when_a_step_failed(dag):
    assert dag.get_task("status").trigger_rule == "all_done"
    assert dag.get_task("incident").trigger_rule == "all_done"  # status exits 1 on a failed run
    assert dag.get_task("brief").trigger_rule == "all_done"
    # the last step that fails with the deploy, so that a good brief can't hide it
    assert dag.get_task("deployed").trigger_rule == "all_success"
    assert dag.get_task("review").trigger_rule == "all_done"
    assert dag.get_task("deploy").trigger_rule == "all_done"
    # the archive and prune only run after a good promote, so a failed run is marked failed;
    # prune runs when the archive is switched off (skipped), never when it failed
    assert dag.get_task("drive").trigger_rule == "all_success"
    assert dag.get_task("prune").trigger_rule == "none_failed"
    assert downstream(dag, "prune") == set()


def test_the_schedule_is_daily_with_no_replays_and_one_run_at_a_time(dag):
    assert dag.catchup is False
    assert dag.max_active_runs == 1
    assert dag.get_task("build").retries == 0
    assert dag.get_task("fetch").retries == 2
    assert dag.get_task("check").retries == 2


def test_every_step_is_a_grumble_command_logged_under_the_run_id(dag):
    for task in dag.tasks:
        if task.task_id == "deployed":
            continue  # no command: it only passes on the deploy's result
        if task.task_id not in {"deploy"}:
            assert "grumble " in task.bash_command, task.task_id
        assert task.env == {"GRUMBLE_RUN_ID": "{{ run_id }}"}
        assert task.skip_on_exit_code == [99]
