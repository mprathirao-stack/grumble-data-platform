"""Incident drafts (#77): evidence tools, the citation check and the tool loop (a fake model)."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from grumble import cli, incident, ops, paths

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
CASES = Path(__file__).resolve().parents[1] / "evals" / "incidents" / "cases"


def test_published_evidence_has_no_local_paths_or_terminal_colours():
    line = '\x1b[0m  File "/Users/someone/repo/src/grumble/cli.py", line 3 /tmp/x/data/runs'
    shown = incident.public(line)
    assert shown == '  File "…/src/grumble/cli.py", line 3 …'
    assert incident.public("cannot open /root/.cache/x") == "cannot open ~"


def test_a_steps_output_is_read_from_airflows_log(tmp_path: Path):
    folder = tmp_path / "dag_id=grumble_daily" / "run_id=r1" / "task_id=check"
    folder.mkdir(parents=True)
    hook = "airflow.task.hooks.airflow.providers.standard.hooks.subprocess.SubprocessHook"
    events = [
        {"logger": "airflow.task", "event": "starting"},
        {"logger": hook, "event": "Running command: ['bash', '-c', 'uv run grumble check']"},
        {"logger": hook, "event": "Output:"},
        {"logger": hook, "event": "httpx.HTTPStatusError: Client error '404 Not Found'"},
    ]
    (folder / "attempt=1.log").write_text("old\n")
    (folder / "attempt=2.log").write_text("\n".join(json.dumps(e) for e in events) + "\nnot json\n")
    assert incident.step_output(tmp_path, "r1", "check") == [
        "httpx.HTTPStatusError: Client error '404 Not Found'"
    ]
    assert incident.step_output(tmp_path, "r1", "build") == []


def test_only_claims_citing_lines_the_model_saw_with_their_numbers_are_kept():
    seen = {
        "out:check:3": "Client error '404 Not Found' for url x",
        "copy:2026-12-09": "1,234 rows",
    }
    form = {
        "cause": "source unavailable",
        "cause_text": "The bulk file answered 404.",
        "cause_evidence": ["[out:check:3] Client error '404 Not Found' for url x"],  # as shown
        "claims": [
            {"text": "The copy has 1234 rows.", "evidence": ["copy:2026-12-09"]},  # commas ignored
            {"text": "The copy has 5,000 rows.", "evidence": ["copy:2026-12-09"]},  # not in it
            {"text": "The disk is full.", "evidence": ["disk:free"]},  # never seen
            {"text": "Something failed.", "evidence": []},
        ],
        "checks": ["a", "b", "c", "d"],
    }
    kept, dropped = incident.checked(form, seen)
    assert kept["cause"] == "source unavailable"
    assert kept["cause_evidence"] == [{"id": "out:check:3", "text": seen["out:check:3"]}]
    assert [c["text"] for c in kept["claims"]] == ["The copy has 1234 rows."]
    assert dropped == 3
    assert kept["checks"] == ["a", "b", "c"]


def test_a_cause_keeps_its_evidence_when_only_its_sentence_is_unsupported():
    seen = {"dbt:1": "stg_complaints error: Out of Memory Error"}
    form = {
        "cause": "out of memory",
        "cause_text": "7 models ran out of memory.",  # a count the model made, not in the line
        "cause_evidence": ["dbt:1"],
        "claims": [],
        "checks": [],
    }
    kept, _ = incident.checked(form, seen)
    assert (kept["cause"], kept["cause_text"]) == ("out of memory", None)
    nothing, _ = incident.checked({**form, "cause_evidence": ["dbt:9"]}, seen)
    assert (nothing["cause"], nothing["cause_evidence"]) == ("unknown", [])


def test_a_failed_step_with_no_recorded_result_is_pointed_out():
    bundle = json.loads((CASES / "killed_build.json").read_text())["bundle"]
    lines = dict(incident.tool_lines(bundle, "run_steps", {}))
    assert "no result was recorded for step build" in lines["run:unrecorded"]
    ok = json.loads((CASES / "api_outage.json").read_text())["bundle"]
    assert "run:unrecorded" not in dict(incident.tool_lines(ok, "run_steps", {}))
    assert incident.tool_lines(ok, "nope", {}) == [("error:nope", "there is no tool called nope")]


def fake_model(answers: list[dict[str, Any]], seen: list[dict[str, Any]]) -> httpx.Client:
    """An OpenAI-compatible endpoint that replies with `answers` in turn and records requests."""

    def serve(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "fake-model"}]})
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": answers.pop(0)}]})

    return httpx.Client(base_url="http://model.test/v1", transport=httpx.MockTransport(serve))


def call(name: str, args: dict[str, str] | None = None, n: int = 1) -> dict[str, Any]:
    arguments = json.dumps(args or {})
    return {"id": f"c{n}", "type": "function", "function": {"name": name, "arguments": arguments}}


def test_the_draft_investigates_with_tools_then_fills_in_the_form():
    bundle = json.loads((CASES / "api_outage.json").read_text())["bundle"]
    form = {
        "cause": "source unavailable",
        "cause_text": "The API answered 503.",
        "cause_evidence": ["src:api"],
        "claims": [{"text": "The API answered 503.", "evidence": ["src:api"]}],
        "checks": ["Check the API again later."],
    }
    requests: list[dict[str, Any]] = []
    answers = [
        {
            "content": "",
            "tool_calls": [call("step_output", {"step": "api"}), call("source_status")],
        },
        {"content": "That is enough."},
        {"content": json.dumps(form)},
    ]
    with fake_model(answers, requests) as client:
        drafted = incident.draft(bundle, client)
    assert drafted.tool_calls == ["step_output(api)", "source_status"]
    assert drafted.cause == "source unavailable" and len(drafted.claims) == 1
    tool_replies = [m for m in requests[1]["messages"] if m["role"] == "tool"]
    assert tool_replies[1]["content"].startswith("[src:bulk_file] HTTP 200")
    assert requests[-1]["response_format"]["type"] == "json_schema"
    assert "tools" not in requests[-1]  # the form is filled in without tools


def test_the_tool_loop_stops_at_its_limit():
    bundle = json.loads((CASES / "api_outage.json").read_text())["bundle"]
    form = {"cause": "unknown", "cause_text": "", "cause_evidence": [], "claims": [], "checks": []}
    greedy = {"content": "", "tool_calls": [call("disk_space", n=i) for i in range(5)]}
    requests: list[dict[str, Any]] = []
    with fake_model([greedy, greedy, {"content": json.dumps(form)}], requests) as client:
        drafted = incident.draft(bundle, client)
    assert len(drafted.tool_calls) == incident.MAX_TOOL_CALLS
    assert drafted.cause == "unknown"
    assert len(requests) == 3  # 5 calls, then 3 of the next 5, then the form


def log(data: Path, run: str, step: str, error: str | None = None) -> None:
    ops.record_step(data, run, step, NOW, 1.0, error)


def test_the_status_page_shows_a_draft_only_for_a_failed_run(tmp_path: Path):
    data, out = tmp_path / "data", tmp_path / "site"
    for step in ops.STEPS:
        log(data, "good", step)
    log(data, "bad", "preflight", "RuntimeError: only 3.0 GB free")
    ops.write_status(data, out, "good", NOW)
    ops.write_status(data, out, "bad", NOW)
    draft = {"cause": "out of disk", "claims": [], "person": None}
    ops.incident_file(data, "bad").write_text(json.dumps(draft))
    ops.incident_file(data, "good").write_text(json.dumps(draft))  # ignored: the run succeeded
    status = ops.render_status(data, out, NOW)
    by_id = {r["run_id"]: r for r in status["runs"]}
    assert by_id["bad"]["incident"] == draft
    assert by_id["good"]["incident"] is None
    assert json.loads((out / "status.json").read_text()) == status


def test_the_incident_step_does_nothing_after_a_good_run_and_never_fails(
    tmp_path: Path, monkeypatch, capsys
):
    data = tmp_path / "data"
    monkeypatch.setattr(paths, "DATA_DIR", data)
    monkeypatch.setattr(paths, "WEB_DATA", tmp_path / "site")
    monkeypatch.setattr(paths, "DBT_TARGET", tmp_path / "target")
    monkeypatch.setattr(incident, "source_status", lambda *a: {"api": "HTTP 200"})
    for step in ops.STEPS:
        log(data, "good", step)
    assert cli.run_incident(cli_args("good")) == 0
    assert "nothing to draft" in capsys.readouterr().out
    log(data, "bad", "preflight", "RuntimeError: only 3.0 GB free")
    ops.write_status(data, tmp_path / "site", "bad", NOW)
    assert cli.run_incident(cli_args("bad", endpoint="http://127.0.0.1:9/v1")) == 0
    assert "skipped, no model answered" in capsys.readouterr().out
    assert not ops.incident_file(data, "bad").exists()


def cli_args(run_id: str, endpoint: str = incident.DEFAULT_ENDPOINT):
    import argparse

    return argparse.Namespace(run_id=run_id, endpoint=endpoint, airflow_logs=None)
