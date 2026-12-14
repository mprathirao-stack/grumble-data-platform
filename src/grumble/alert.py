"""Tell someone when the daily run fails: one GitHub issue per outage, closed by the next good run.

The `alert` step runs last in every daily run, whether the run succeeded or not. It reads the run's
log (data/runs/<run>.jsonl) and:

- after a failed run, opens an issue labelled "run failed" naming the failed step and its error, or
  comments on the one already open, so a failure that lasts a week is one issue, not seven;
- after a good run, comments and closes that issue.

The issue is public, so it carries only what the public status page already shows: the step and its
error with local folders taken out (ops.public_error). It talks to GitHub's REST API with a token
limited to this repository's issues (GRUMBLE_ALERT_TOKEN); see docs/operations.md.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from grumble import ops

LABEL = "run failed"
STATUS_PAGE = "https://grumble.mprathi.com/status"
# Steps after the data steps that can also fail a run. `status` is left out: it exits 1 to mark a
# failed run, which is the same failure again; `alert` is this step.
LATER_STEPS = ["drive", "prune", "deploy"]


@dataclass(frozen=True)
class Failure:
    step: str
    error: str | None


def failures(data_dir: Path, run_id: str) -> list[Failure]:
    """The run's failed steps: the first data step that failed or never ran (the ones after it
    never ran because of it), then any later step that failed."""
    summary = ops.summarize(data_dir, run_id, finished=datetime.now(UTC))
    found = [
        Failure(s["step"], s["error"] or "did not run")
        for s in summary["steps"]
        if s["status"] != "ok"
    ][:1]
    latest = {line["step"]: line for line in ops.read_run(data_dir, run_id)}
    found += [
        Failure(step, latest[step]["error"])
        for step in LATER_STEPS
        if step in latest and not latest[step]["ok"]
    ]
    return found


def title(found: list[Failure]) -> str:
    return "Daily run failed at " + ", ".join(f.step for f in found)


def body(run_id: str, found: list[Failure]) -> str:
    lines = [f"Run `{run_id}` failed.", ""]
    lines += [f"- **{f.step}**: {f.error or 'failed'}" for f in found]
    lines += [
        "",
        f"The [status page]({STATUS_PAGE}) shows every step. The full log is in Airflow on the"
        ' machine that runs the pipeline. docs/operations.md, "When a run fails", says what to do.',
        "",
        "The next run that succeeds closes this issue.",
    ]
    return "\n".join(lines)


class GitHub:
    """The four issue calls the alert needs, on one repository."""

    def __init__(self, repo: str, token: str, transport: httpx.BaseTransport | None = None):
        self.client = httpx.Client(
            base_url=f"https://api.github.com/repos/{repo}",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            timeout=30,
            transport=transport,
        )

    def _call(self, method: str, path: str, **kwargs: Any) -> Any:
        response = self.client.request(method, path, **kwargs)
        response.raise_for_status()
        return response.json()

    def open_alert(self) -> int | None:
        issues = self._call("GET", "/issues", params={"labels": LABEL, "state": "open"})
        return min((i["number"] for i in issues), default=None)

    def create(self, title: str, body: str) -> int:
        return self._call(
            "POST", "/issues", json={"title": title, "body": body, "labels": [LABEL]}
        )["number"]

    def comment(self, number: int, body: str) -> None:
        self._call("POST", f"/issues/{number}/comments", json={"body": body})

    def close(self, number: int) -> None:
        self._call(
            "PATCH", f"/issues/{number}", json={"state": "closed", "state_reason": "completed"}
        )


def sync(github: GitHub, run_id: str, found: list[Failure]) -> str:
    """Open, update or close the alert issue for this run's outcome; say what was done."""
    number = github.open_alert()
    if found:
        if number is None:
            return f"opened #{github.create(title(found), body(run_id, found))}"
        github.comment(number, body(run_id, found))
        return f"commented on #{number}"
    if number is None:
        return "run succeeded; no alert open"
    github.comment(number, f"Run `{run_id}` succeeded, so this is fixed.")
    github.close(number)
    return f"closed #{number}"
