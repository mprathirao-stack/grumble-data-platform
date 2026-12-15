"""The approval desk: a decision belongs to the exact text, and the site gets totals only."""

import importlib.util
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from grumble import cli, desk, ops, paths

NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)
CONTRACTS = paths.PROJECT_ROOT / "contracts"


def put(data: Path, text: str = "Add a filter.", draft_id: str = "issue-1") -> bool:
    return desk.add(data, "issue", draft_id, "A filter", text, ["[f1] hard to find"], "m", NOW)


def seen(data: Path, draft_id: str = "issue-1") -> str:
    draft = next(d for d in desk.drafts(data) if d["id"] == draft_id)
    return desk.sha(draft["title"], draft["text"])


def decide(data: Path, decision: str, **extra: Any) -> None:
    desk.decide(data, "issue-1", seen(data), decision, NOW, **extra)


def test_a_draft_waits_until_a_person_approves_it(tmp_path: Path):
    assert put(tmp_path) is True
    assert desk.approved(tmp_path, "issue-1") is None
    decide(tmp_path, desk.APPROVED)
    assert desk.waiting(tmp_path) == []
    assert (desk.approved(tmp_path, "issue-1") or {})["text"] == "Add a filter."


def test_an_approval_stops_counting_when_the_text_changes(tmp_path: Path):
    put(tmp_path)
    decide(tmp_path, desk.APPROVED)
    put(tmp_path, "Delete everything.")  # the model drafts it again
    assert desk.approved(tmp_path, "issue-1") is None
    decide(tmp_path, desk.APPROVED)
    path = desk.folder(tmp_path) / "drafts" / "issue-1.json"
    path.write_text(path.read_text().replace("Delete", "Remove"))  # or the file is edited
    assert desk.approved(tmp_path, "issue-1") is None


def test_a_fix_is_approved_as_the_person_wrote_it_and_kept_when_the_draft_is_added_again(
    tmp_path: Path,
):
    put(tmp_path)
    decide(tmp_path, desk.CHANGED, title="A filter", text="Add two.", reason="One isn't enough")
    assert put(tmp_path) is False
    assert (desk.approved(tmp_path, "issue-1") or {})["text"] == "Add two."
    assert desk.decisions(tmp_path)[0]["before"]["text"] == "Add a filter."


def test_a_draft_sent_back_is_not_approved_until_it_is_written_again(tmp_path: Path):
    put(tmp_path)
    decide(tmp_path, desk.SENT_BACK, reason="Already exists")
    assert desk.approved(tmp_path, "issue-1") is None and desk.waiting(tmp_path) == []
    put(tmp_path, "Add another filter.")
    assert len(desk.waiting(tmp_path)) == 1


def test_a_decision_on_text_the_person_did_not_see_is_refused(tmp_path: Path):
    put(tmp_path)
    old = seen(tmp_path)
    put(tmp_path, "Something else.")
    with pytest.raises(ValueError, match="changed after you opened it"):
        desk.decide(tmp_path, "issue-1", old, desk.APPROVED, NOW)
    assert desk.decisions(tmp_path) == []


@pytest.mark.parametrize(
    ("decision", "extra"),
    [
        (desk.SENT_BACK, {}),
        (desk.CHANGED, {"title": "A filter", "text": "New"}),  # no reason
        (desk.CHANGED, {"title": "A filter", "text": "Add a filter.", "reason": "x"}),  # no change
        (desk.CHANGED, {"title": "A filter", "text": " ", "reason": "x"}),
        ("maybe", {"reason": "x"}),
    ],
)
def test_an_incomplete_decision_is_refused(tmp_path: Path, decision: str, extra: dict[str, str]):
    put(tmp_path)
    with pytest.raises(ValueError):
        decide(tmp_path, decision, **extra)
    assert desk.decisions(tmp_path) == []


@pytest.mark.parametrize("bad", ["../../secrets", "A", "", "x/y"])
def test_a_draft_id_cannot_leave_the_folder(tmp_path: Path, bad: str):
    with pytest.raises(ValueError, match="not a draft id"):
        put(tmp_path, draft_id=bad)


def test_the_site_gets_totals_and_no_text(tmp_path: Path):
    put(tmp_path, "Secret wording.")
    decide(tmp_path, desk.SENT_BACK, reason="Private reason")
    written = desk.publish(tmp_path, tmp_path).read_text()
    data = json.loads(written)
    jsonschema.validate(data, json.loads((CONTRACTS / "desk.schema.json").read_text()))
    assert next(k for k in data["kinds"] if k["kind"] == "issue")["sent_back"] == 1
    assert "Secret" not in written and "Private" not in written


def failed_run(data: Path) -> None:
    ops.record_step(data, "scheduled__1", "preflight", NOW, 1.0, "RuntimeError: disk full")
    ops.write_status(data, data / "site", "scheduled__1", NOW)
    line = {"id": "run:preflight", "text": "only 3 GB free"}
    draft = {
        "cause": "out of disk",
        "cause_text": "The disk was nearly full.",
        "cause_evidence": [line],
        "claims": [{"text": "Only 3 GB were free.", "evidence": [line]}],
        "checks": ["Remove old copies."],
        "dropped_claims": 0,
        "tool_calls": ["disk_space"],
        "model": "m",
        "drafted_at": NOW.isoformat(),
    }
    ops.incident_file(data, "scheduled__1").write_text(json.dumps(draft))


@pytest.mark.parametrize(
    ("decision", "extra", "person"),
    [
        (None, {}, None),
        (desk.APPROVED, {}, {"decision": "approved", "text": None}),
        (
            desk.CHANGED,
            {"title": "Likely cause: a full disk", "text": "Old copies filled it.", "reason": "x"},
            {"decision": "changed", "text": "Likely cause: a full disk\nOld copies filled it."},
        ),
        (desk.SENT_BACK, {"reason": "wrong"}, "not shown"),
    ],
)
def test_the_status_page_follows_the_decision_on_an_incident(
    tmp_path: Path, decision, extra, person
):
    failed_run(tmp_path)
    assert (desk.add_incidents(tmp_path), desk.add_incidents(tmp_path)) == (1, 0)
    [draft] = desk.waiting(tmp_path)
    assert draft["evidence"] == ["[run:preflight] only 3 GB free"]
    if decision:
        desk.decide(tmp_path, draft["id"], seen(tmp_path, draft["id"]), decision, NOW, **extra)
    status = ops.render_status(tmp_path, tmp_path / "site", NOW)
    jsonschema.validate(status, json.loads((CONTRACTS / "status.schema.json").read_text()))
    incident = status["runs"][0]["incident"]
    assert (incident["person"] if incident else "not shown") == person


@pytest.mark.parametrize("drafts", [0, 1])
def test_the_page_runs_with_and_without_drafts(tmp_path: Path, monkeypatch, drafts: int):
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path)
    if drafts:
        put(tmp_path, "<img src=x onerror=alert(1)>")
    spec = importlib.util.spec_from_file_location(
        "desk_page", paths.PROJECT_ROOT / "notebooks" / "desk.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    outputs, defs = module.app.run()
    html = "".join(o.text for o in outputs if hasattr(o, "text"))
    assert "Approval desk" in html and "<img src=x" not in html
    # marimo drops the click handler of a button that has no name of its own
    assert {"approve", "fix", "send_back"} <= set(defs.keys()) or not drafts


def test_the_page_opens_on_this_machine_only_and_needs_a_token(monkeypatch):
    ran: list[list[str]] = []
    monkeypatch.setattr(
        cli.subprocess,
        "run",
        lambda command, **_: ran.append(command) or subprocess.CompletedProcess(command, 0),
    )
    assert cli.main(["desk"]) == 0
    assert "--token" in ran[0] and "--no-token" not in ran[0]
    assert ran[0][ran[0].index("--host") + 1] == "127.0.0.1"


def test_approving_a_persons_own_wording_again_keeps_it_theirs(tmp_path: Path):
    put(tmp_path)
    decide(tmp_path, desk.CHANGED, title="A filter", text="Add two.", reason="One isn't enough")
    decide(tmp_path, desk.APPROVED)
    [draft] = desk.drafts(tmp_path)
    assert draft["state"] == desk.CHANGED and draft["text"] == "Add two."


def test_a_corrected_diff_keeps_its_last_line_break(tmp_path: Path):
    diff = "--- a/x\n+++ b/x\n@@ -1,2 +1,2 @@\n-a\n+b\n \n"
    desk.add(tmp_path, "change", "change-1", "t", diff, [], "m", NOW)
    edited = diff.replace("+b", "+c").rstrip("\n")
    desk.decide(
        tmp_path, "change-1", seen(tmp_path, "change-1"), desk.CHANGED, NOW, "why", "t", edited
    )
    assert desk.drafts(tmp_path)[0]["text"].endswith("\n")
