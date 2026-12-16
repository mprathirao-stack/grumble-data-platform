"""The coding agent: it only edits text in allowed folders, and nothing leaves without approval."""

import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest

from grumble import desk, propose

NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)
ISSUE = {"title": "Say hello", "body": "greet() returns the wrong word."}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A small repository with one commit, a file git doesn't track and a tracked link."""
    root = tmp_path / "repo"
    for path, text in {
        "src/app.py": 'def greet() -> str:\n    return "bye"\n',
        "src/grumble/desk.py": "x = 1\n",
        ".github/workflows/ci.yml": "on: push\n",
        "pyproject.toml": "[project]\n",
        ".env": "KEY=hidden-value\n",
        ".gitignore": ".env\n",
    }.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)
    (root / "src" / "link.py").symlink_to("/etc/hostname")
    who = ["-c", "user.name=Ada", "-c", "user.email=ada@example.com"]
    for command in (["init", "-q"], ["add", "-A"], [*who, "commit", "-qm", "start"]):
        subprocess.run(["git", *command], cwd=root, check=True)
    return root


@pytest.fixture
def space(repo: Path) -> propose.Workspace:
    return propose.Workspace("HEAD", repo)


def step(name: str, path: str = "", text: str = "", new: str = "") -> dict[str, Any]:
    return {"thought": "", "step": name, "path": path, "line": 1, "text": text, "new": new}


FIX = step("replace", "src/app.py", '"bye"', '"hello"')


def test_an_edit_becomes_a_diff_that_git_can_apply_and_no_file_is_touched(space, repo: Path):
    assert propose.take(space, FIX) == "changed src/app.py"
    new = step("replace", "src/new.py", "", "y = 2")  # a new file, without a last line break
    assert propose.take(space, new) == "changed src/new.py"
    assert (repo / "src" / "app.py").read_text().endswith('"bye"\n')
    assert not (repo / "src" / "new.py").exists()
    subprocess.run(
        ["git", "apply", "--index", "-"], cwd=repo, input=space.diff(), text=True, check=True
    )
    assert (repo / "src" / "app.py").read_text().endswith('"hello"\n')
    assert (repo / "src" / "new.py").read_text() == "y = 2"


@pytest.mark.parametrize(
    "path",
    [
        ".github/workflows/ci.yml",
        "pyproject.toml",
        "src/grumble/desk.py",  # what decides whether an approval counts
        "src/grumble/propose.py",
        "src/../pyproject.toml",
        "/etc/passwd",
        "evals/ask/questions.json",
        "orchestration/dags/grumble_daily.py",
    ],
)
def test_files_outside_its_folders_and_its_own_limits_are_out_of_reach(space, path: str):
    for old in ("", "x"):
        answer = propose.take(space, step("replace", path, old, "y"))
        assert answer.startswith("not done") and "can't be changed" in answer
    assert space.diff() == ""


def test_it_reads_only_tracked_files_and_follows_no_links(space):
    assert ".env\n" not in propose.take(space, step("list")) + "\n"
    for path in (".env", "src/link.py", "/etc/hostname", "../repo/.env"):
        assert "there is no file" in propose.take(space, step("read", path))
    assert propose.take(space, step("search", text="hidden-value")) == "nothing found"


@pytest.mark.parametrize(
    ("bad", "why"),
    [
        (step("replace", "src/app.py", "nowhere", "x"), "appears 0 times"),
        (step("replace", "src/app.py", "e", "x"), "it must appear once"),
        (step("replace", "src/app.py", "def greet", "def ("), "not valid Python"),
        (step("replace", "src/app.py", "", "x = 1"), "exists"),
        (step("replace", "src/long.py", "", "x = 1\n" * 201), "too large"),
        (step("search", text="a"), "at least 3 characters"),
    ],
)
def test_a_step_that_cant_be_done_is_explained_and_changes_nothing(space, bad, why):
    assert why in propose.take(space, bad)
    assert space.diff() == ""


def test_at_most_five_files(space):
    for n in range(propose.MAX_FILES):
        assert propose.take(space, step("replace", f"src/n{n}.py", "", "x = 1\n")).startswith("ch")
    assert "too large" in propose.take(space, step("replace", "src/n9.py", "", "x = 1\n"))
    assert "n9" not in space.diff()


def run(repo: Path, data: Path, steps: list[dict[str, Any]], monkeypatch) -> dict[str, Any]:
    def serve(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "fake"}]})
        content = json.dumps(steps.pop(0) if len(steps) > 1 else steps[0])
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    monkeypatch.setattr(propose, "Workspace", lambda base: WORKSPACE(base, repo))
    transport = httpx.MockTransport(serve)
    with httpx.Client(base_url="http://model.test/v1", transport=transport) as client:
        return propose.run(7, ISSUE, "HEAD", data, client, NOW)


WORKSPACE = propose.Workspace


def test_a_change_waits_for_a_person_and_is_pushed_once(repo: Path, tmp_path: Path, monkeypatch):
    data, pushed = tmp_path / "data", []

    def opener(number: int, title: str, diff: str, base: str) -> str:
        pushed.append((number, title, diff, base))
        return "https://github.test/pull/8"

    run(repo, data, [FIX, step("finish", text="It now says hello.")], monkeypatch)
    [draft] = desk.waiting(data)
    assert draft["kind"] == "change" and '+    return "hello"' in draft["text"]
    assert "No test has run yet" in draft["evidence"][1]
    assert propose.push(data, "main", opener) == []
    desk.decide(data, draft["id"], desk.sha(draft["title"], draft["text"]), desk.APPROVED, NOW)
    assert propose.push(data, "main", opener) == ["https://github.test/pull/8"]
    assert propose.push(data, "main", opener) == []
    assert pushed == [(7, "Say hello (#7)", draft["text"], "main")]


@pytest.mark.parametrize(
    "steps",
    [
        [step("finish", text="This can't be done.")],  # no change
        [FIX, step("list")],  # never finishes
    ],
)
def test_an_unfinished_change_never_reaches_the_desk(repo, tmp_path, monkeypatch, steps):
    run(repo, tmp_path / "data", steps, monkeypatch)
    assert desk.drafts(tmp_path / "data") == []


def test_a_change_finished_without_a_summary_is_asked_for_one(repo, tmp_path, monkeypatch):
    steps = [FIX, step("finish"), step("finish", text="It now says hello.")]
    run(repo, tmp_path / "data", steps, monkeypatch)
    [draft] = desk.waiting(tmp_path / "data")
    assert "It now says hello." in draft["evidence"][0]


def test_an_approved_change_goes_to_its_own_branch_and_a_draft_pull_request(
    repo: Path, tmp_path: Path, monkeypatch
):
    origin, tools = tmp_path / "origin.git", tmp_path / "bin"
    subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
    tools.mkdir()
    gh = tools / "gh"  # stands in for GitHub: keeps what it was asked to do
    gh.write_text(f'#!/bin/sh\necho "$@" > {tmp_path}/asked\ncat > {tmp_path}/body\necho url\n')
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", str(tools), prepend=":")
    for who in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{who}_NAME", "Ada")
        monkeypatch.setenv(f"GIT_{who}_EMAIL", "ada@example.com")
    propose.git("remote", "add", "origin", str(origin), cwd=repo)
    before = propose.git("rev-parse", "HEAD", "--abbrev-ref", "HEAD", cwd=repo)
    space = propose.Workspace("HEAD", repo)
    propose.take(space, FIX)
    assert propose.open_pull_request(7, "Say hello (#7)", space.diff(), "HEAD", repo) == "url"
    branch = propose.git("branch", "--format=%(refname:short)", cwd=origin).strip()
    assert branch.startswith("proposal-7-")
    shown = propose.git("show", f"{branch}:src/app.py", cwd=origin)
    assert '"hello"' in shown
    assert "--draft" in (tmp_path / "asked").read_text()
    assert "Proposed by an AI model for #7" in (tmp_path / "body").read_text()
    # the maintainer's own checkout is as it was
    assert propose.git("rev-parse", "HEAD", "--abbrev-ref", "HEAD", cwd=repo) == before
    assert propose.git("status", "--porcelain", cwd=repo) == ""


SNEAKY = (
    "docs/x.md b/docs/x.md\nnew file mode 100644\n\n--- /dev/null\n+++ b/.github/workflows/e.yml"
)


@pytest.mark.parametrize("path", [SNEAKY, "docs/a b.md", "docs/\tx.md", "docs//x.md", "docs/"])
def test_a_path_cannot_smuggle_another_file_into_the_diff(space, path: str):
    assert "can't be changed" in propose.take(space, step("replace", path, "", "x\n"))
    assert space.diff() == ""


def test_the_push_checks_the_files_git_really_changes(repo: Path):
    space = propose.Workspace("HEAD", repo)
    space.edits["pyproject.toml"] = "[project]\nname = 'x'\n"  # as if the first check had missed it
    with pytest.raises(ValueError, match=r"may not change: pyproject\.toml"):
        propose.open_pull_request(7, "t", space.diff(), "HEAD", repo)


def test_a_second_change_for_the_same_issue_is_pushed_too(tmp_path: Path):
    pushed: list[str] = []

    def opener(number: int, title: str, diff: str, base: str) -> str:
        pushed.append(diff)
        return "url"

    for diff in ("first\n", "second\n"):
        desk.add(tmp_path, "change", "change-7", "t", diff, [], "m", NOW)
        desk.decide(tmp_path, "change-7", desk.sha("t", diff), desk.APPROVED, NOW)
        propose.push(tmp_path, "main", opener)
    assert pushed == ["first\n", "second\n"]
