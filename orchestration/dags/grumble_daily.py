"""Grumble's daily run: new complaints in, every test passed, the live site refreshed.

Airflow only decides when each step runs and what happens when one fails. Every step is a plain
`grumble <step>` command from the pipeline itself, so any of them can be run by hand the same way.
The run works in a checkout of the newest *release* (never unreviewed code) and shares one data
folder (CFPB_DATA_DIR) with it.

Settings come from the service's environment, never from this file:
  CFPB_DATA_DIR             the data folder (raw files, lake, warehouse, run logs)
  GRUMBLE_UPDATE_CHECKOUT   "1": move this checkout to the newest release before each run
  GRUMBLE_DEPLOY_COMMAND    the command that deploys the refreshed data; unset: no deploy
  GRUMBLE_DRIVE_FOLDER      copy downloaded zips to this Google Drive folder before pruning
                            (the machine's own gcloud sign-in); unset: no cold archive
  GRUMBLE_DRIVE_KEEP        archived copies to keep on Drive (default 8)
  GRUMBLE_PRUNE_KEEP        delete downloaded zips already in bronze but the newest N;
                            unset: keep them all
  GRUMBLE_BULK_EVERY_DAYS   how often to take a copy of the bulk file (default 1: daily, stored as
                            its changes since #32)
"""

from datetime import datetime, timedelta
from pathlib import Path

from airflow.providers.standard.operators.bash import BashOperator
from airflow.providers.standard.operators.empty import EmptyOperator
from airflow.sdk import DAG, TriggerRule

ROOT = Path(__file__).resolve().parents[2]  # the checkout this DAG file lives in
STAGING = "web/.data-next"  # new site data is built here, then swapped in whole
SITE = "https://grumble.mprathi.com"  # the brief checks that the deploy reached it
SKIP = 99  # a step that exits with this code is shown as skipped, not failed

UPDATE = """
if [ "${GRUMBLE_UPDATE_CHECKOUT:-0}" = "1" ]; then
  git fetch --quiet --tags origin
  release=$(git describe --tags --abbrev=0 origin/main)
  git checkout --quiet --detach "$release"
  echo "checkout: $release"
  uv sync --locked --quiet
  (cd web && bun install --frozen-lockfile --silent)
fi
"""


def grumble(step: str) -> str:
    return f"uv run --locked grumble {step}"


with DAG(
    dag_id="grumble_daily",
    description="CFPB complaints: fetch, land, pull the API, build and test, publish, deploy",
    doc_md=__doc__,
    schedule="30 11 * * *",  # 11:30 UTC, early morning in the US
    start_date=datetime(2026, 12, 10),
    catchup=False,  # a missed day is not replayed: the next run catches up by itself
    max_active_runs=1,  # runs share one warehouse file
    dagrun_timeout=timedelta(hours=3),
    default_args={
        "cwd": str(ROOT),
        "append_env": True,
        "env": {"GRUMBLE_RUN_ID": "{{ run_id }}"},
        "skip_on_exit_code": SKIP,
        "retries": 1,
        "retry_delay": timedelta(minutes=10),
    },
    tags=["grumble"],
) as dag:
    preflight = BashOperator(
        task_id="preflight",
        doc_md="Move to the newest release (if enabled), then check there is room on disk.",
        bash_command=UPDATE + grumble("preflight --min-free-gb 15"),
    )
    fetch = BashOperator(
        task_id="fetch",
        doc_md="Download the bulk file if a copy is due and the CFPB published a new one.",
        bash_command=grumble("fetch --every-days ${GRUMBLE_BULK_EVERY_DAYS:-1}"),
        retries=2,
    )
    bronze = BashOperator(
        task_id="bronze",
        doc_md="Land any new copy as bronze Parquet and commit it to the Iceberg table.",
        bash_command=grumble("bronze"),
    )
    api = BashOperator(
        task_id="api",
        doc_md="Pull the last 30 days from the CFPB's search API (dlt, merged on complaint id).",
        bash_command=grumble("api"),
        retries=2,
    )
    check = BashOperator(
        task_id="check",
        doc_md="Keep a same-day copy of the bulk file (Parquet only) to check the API against.",
        bash_command=grumble("check"),
        retries=2,
    )
    enforcement = BashOperator(
        task_id="enforcement",
        doc_md=(
            "Fetch the CFPB's enforcement actions once a week (one page every 1.5 seconds, about"
            " 10 minutes) and load the newest copy into the warehouse."
        ),
        bash_command=grumble("enforcement --every-days ${GRUMBLE_ENFORCEMENT_EVERY_DAYS:-7}"),
        retries=2,
    )
    fdic = BashOperator(
        task_id="fdic",
        doc_md="Fetch every active bank's deposits from the FDIC once a week and load them.",
        bash_command=grumble("fdic --every-days ${GRUMBLE_FDIC_EVERY_DAYS:-7}"),
        retries=2,
    )
    census = BashOperator(
        task_id="census",
        doc_md="Fetch the Census Bureau's state population estimates when a new year is out.",
        bash_command=grumble("census"),
        retries=2,
    )
    build = BashOperator(
        task_id="build",
        doc_md="dbt build: every model and every data test. One failed test stops the run here.",
        bash_command=grumble("build"),
        retries=0,  # a failed test fails the same way twice
    )
    publish = BashOperator(
        task_id="publish",
        doc_md="Write the site's data files into a staging folder.",
        bash_command=f"rm -rf {STAGING} && " + grumble(f"publish --out {STAGING}"),
    )
    report = BashOperator(
        task_id="report",
        doc_md="Run the findings notebook into the staging folder.",
        bash_command=grumble(f"report --out {STAGING}"),
    )
    promote = BashOperator(
        task_id="promote",
        doc_md="Swap the staging folder in as the site's data, all at once.",
        bash_command=grumble(f"promote {STAGING}"),
    )
    score = BashOperator(
        task_id="score",
        doc_md="Score the last 30 days of complaints for late-response risk and check the inputs "
        "for drift; first train and register a new model version when one is due. Its output stays "
        "in the data folder: the site's data is already in place.",
        bash_command=grumble("score"),
        retries=0,  # training is deterministic: a failure repeats
    )
    summaries = BashOperator(
        task_id="summaries",
        doc_md="Write a summary for each company page whose facts changed (monthly), with a local "
        "model, keeping only summaries whose every number is one of the facts. Skipped quietly "
        "when no model answers. The next publish puts them on the pages.",
        bash_command=grumble("summaries"),
        retries=0,  # model errors are skipped inside the step; a failure here is a bug
    )
    drive = BashOperator(
        task_id="drive",
        doc_md="Copy downloaded zips to the Google Drive cold archive (checked by MD5) and keep "
        "its newest few. Skipped when no archive folder is set.",
        bash_command='[ -n "${GRUMBLE_DRIVE_FOLDER:-}" ] || exit 99; '
        + grumble("drive --keep ${GRUMBLE_DRIVE_KEEP:-8}"),
        retries=2,
    )
    prune = BashOperator(
        task_id="prune",
        doc_md="Delete downloaded zips already landed in bronze, keeping the newest few.",
        bash_command='[ -n "${GRUMBLE_PRUNE_KEEP:-}" ] || exit 99; '
        + grumble("prune --keep $GRUMBLE_PRUNE_KEEP"),
        # after the archive: runs if it succeeded or is switched off, never if it failed
        trigger_rule=TriggerRule.NONE_FAILED,
    )
    status = BashOperator(
        task_id="status",
        doc_md="Close the run: write the status page's data, whether the run succeeded or not.",
        bash_command=grumble('status --run-id "$GRUMBLE_RUN_ID"'),
        trigger_rule=TriggerRule.ALL_DONE,
        retries=0,  # it exits 1 to mark a failed run; running it again changes nothing
    )
    incident = BashOperator(
        task_id="incident",
        doc_md="After a failed run: a local model investigates with read-only tools and drafts "
        "the likely cause for the status page, each claim citing the log line it came from. Does "
        "nothing after a good run; skipped quietly when no model answers.",
        bash_command=grumble('incident --run-id "$GRUMBLE_RUN_ID"'),
        trigger_rule=TriggerRule.ALL_DONE,
        retries=0,  # model errors are skipped inside the step; a failure here is a bug
    )
    review = BashOperator(
        task_id="review",
        doc_md="Once a week is over, a local model writes its review from facts made by code; "
        "a review with a number that isn't in its facts is held back. Runs after a failed run too, "
        "and waits for the next run when no model answers.",
        bash_command=grumble("review"),
        trigger_rule=TriggerRule.ALL_DONE,
        retries=0,  # model errors are skipped inside the step; a failure here is a bug
    )
    deploy = BashOperator(
        task_id="deploy",
        doc_md="Deploy: fresh data after a good run; after a failed one, yesterday's data and "
        "today's status, so the status page shows the failure.",
        bash_command='[ -n "${GRUMBLE_DEPLOY_COMMAND:-}" ] || exit 99; '
        'GRUMBLE_CHECKOUT="$PWD" bash -c "$GRUMBLE_DEPLOY_COMMAND"',
        trigger_rule=TriggerRule.ALL_DONE,
    )

    # Airflow judges a run by its last steps. The brief comes after deploy and runs whatever
    # happened, so without this second last step a failed deploy would count as a good run.
    deployed = EmptyOperator(task_id="deployed", doc_md="Fails the run when the deploy failed.")
    brief = BashOperator(
        task_id="brief",
        doc_md="A short private list of what needs attention: a failed run, old data, a live site "
        "that is behind, counts outside their forecast, drafts waiting for a person.",
        bash_command=grumble("brief") + f" ${{GRUMBLE_DEPLOY_COMMAND:+--site {SITE}}}",
        trigger_rule=TriggerRule.ALL_DONE,
        retries=0,
    )

    (
        preflight
        >> fetch
        >> bronze
        >> api
        >> check
        >> enforcement
        >> fdic
        >> census
        >> build
        >> publish
        >> report
        >> promote
    )
    # a leaf: if any data step or the archive failed, the whole run is marked failed
    promote >> drive >> prune
    promote >> score
    promote >> summaries
    promote >> status >> incident >> review >> deploy >> [deployed, brief]
