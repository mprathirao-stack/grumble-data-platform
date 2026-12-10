"""The site's pipeline panel reads dbt's run_results.json, which every dbt command rewrites."""

import json

import pytest

from grumble import publish


def write_results(target, which: str, statuses: list[str]) -> None:
    target.mkdir(parents=True, exist_ok=True)
    results = [
        {"unique_id": f"test.grumble.t{i}", "status": s, "execution_time": 0.1}
        for i, s in enumerate(statuses)
    ]
    (target / "run_results.json").write_text(
        json.dumps(
            {
                "metadata": {"generated_at": "2026-12-10T01:00:00Z"},
                "elapsed_time": 1.0,
                "args": {"which": which},
                "results": results,
            }
        )
    )


def test_results_from_dbt_build_are_counted(tmp_path):
    write_results(tmp_path, "build", ["pass", "pass", "warn"])
    run = publish.pipeline_run(tmp_path)
    assert (run["tests"], run["tests_passed"], run["tests_warned"]) == (3, 2, 1)


def test_results_from_any_other_command_are_refused(tmp_path):
    # `dbt docs generate` rewrites run_results.json with every test marked "success", which the
    # site would show as 0 of 46 passing. Publishing must stop instead.
    write_results(tmp_path, "generate", ["success", "success"])
    with pytest.raises(RuntimeError, match="dbt build"):
        publish.pipeline_run(tmp_path)


def test_docs_come_from_their_own_folder(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "static_index.html").write_text("<html></html>")
    assert publish.publish_docs(tmp_path, tmp_path / "site") is not None
