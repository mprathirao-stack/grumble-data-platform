"""A failed run opens one GitHub issue; more failures comment on it; the next good run closes it."""

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx

from grumble import alert, ops

RUN = "scheduled__2026-12-15T11:30:00+00:00"


def log(data: Path, run_id: str, step: str, error: str | None = None) -> None:
    ops.record_step(data, run_id, step, datetime(2026, 12, 15, 11, 30, tzinfo=UTC), 1.0, error)


def good_run(data: Path, run_id: str) -> None:
    for step in [*ops.STEPS, "status", "drive", "prune", "deploy"]:
        log(data, run_id, step)


class FakeGitHub:
    """GitHub's issue endpoints, in memory."""

    def __init__(self) -> None:
        self.issues: dict[int, dict] = {}
        self.comments: dict[int, list[str]] = {}

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/repos/owner/repo")
        if request.method == "GET" and path == "/issues":
            label = request.url.params["labels"]
            found = [
                i for i in self.issues.values() if i["state"] == "open" and label in i["labels"]
            ]
            return httpx.Response(200, json=found)
        payload = json.loads(request.content) if request.content else {}
        if request.method == "POST" and path == "/issues":
            number = len(self.issues) + 1
            self.issues[number] = {"number": number, "state": "open", **payload}
            return httpx.Response(201, json=self.issues[number])
        number = int(path.split("/")[2])
        if request.method == "POST" and path.endswith("/comments"):
            self.comments.setdefault(number, []).append(payload["body"])
            return httpx.Response(201, json={})
        if request.method == "PATCH":
            self.issues[number].update(payload)
            return httpx.Response(200, json=self.issues[number])
        return httpx.Response(404, json={})

    def client(self) -> alert.GitHub:
        return alert.GitHub("owner/repo", "token", transport=httpx.MockTransport(self.handle))


def test_a_good_run_has_no_failures(tmp_path: Path):
    good_run(tmp_path, RUN)
    assert alert.failures(tmp_path, RUN) == []


def test_the_first_failed_data_step_is_named_not_the_ones_that_never_ran(tmp_path: Path):
    log(tmp_path, RUN, "preflight")
    log(tmp_path, RUN, "fetch")
    log(tmp_path, RUN, "bronze", "ShrunkCopy: copy of 2026-12-15 has 2 complaints")
    log(tmp_path, RUN, "status", "exited with code 1")  # the same failure again: not reported
    assert alert.failures(tmp_path, RUN) == [
        alert.Failure("bronze", "ShrunkCopy: copy of 2026-12-15 has 2 complaints")
    ]


def test_a_failed_deploy_after_good_data_steps_is_reported(tmp_path: Path):
    good_run(tmp_path, RUN)
    log(tmp_path, RUN, "deploy", "exited with code 1")
    assert alert.failures(tmp_path, RUN) == [alert.Failure("deploy", "exited with code 1")]


def test_a_run_that_stopped_before_logging_anything_counts_as_failed(tmp_path: Path):
    # e.g. the checkout update failed in the preflight task before `grumble preflight` started
    assert alert.failures(tmp_path, RUN) == [alert.Failure("preflight", "did not run")]


def test_one_issue_per_outage_closed_by_the_next_good_run(tmp_path: Path):
    github = FakeGitHub()
    failed = [alert.Failure("fetch", "ConnectError: timed out")]

    assert alert.sync(github.client(), RUN, failed) == "opened #1"
    issue = github.issues[1]
    assert issue["title"] == "Daily run failed at fetch"
    assert issue["labels"] == [alert.LABEL]
    assert "**fetch**: ConnectError: timed out" in issue["body"]
    assert alert.STATUS_PAGE in issue["body"]

    # the next day fails too: a comment on the same issue, not a second issue
    assert alert.sync(github.client(), "next-run", failed) == "commented on #1"
    assert len(github.issues) == 1

    assert alert.sync(github.client(), "good-run", []) == "closed #1"
    assert github.issues[1]["state"] == "closed"
    assert "good-run" in github.comments[1][-1]

    assert alert.sync(github.client(), "another-good-run", []) == "run succeeded; no alert open"
