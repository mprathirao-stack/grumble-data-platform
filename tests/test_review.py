"""The weekly review: facts worked out by code, a draft checked against them, held back if wrong."""

import argparse
import contextlib
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import jsonschema
import pytest

from grumble import cli, paths, review

CONTRACT = json.loads((paths.PROJECT_ROOT / "contracts" / "reviews.schema.json").read_text())
WEEK = date(2026, 12, 7)  # a Monday
NOW = datetime(2026, 12, 14, 12, tzinfo=UTC)


def runs(failed: dict[int, str] | None = None, missing: tuple[int, ...] = ()) -> list[dict]:
    failed = failed or {}
    return [
        {
            "finished_at": f"{WEEK + timedelta(days=n)}T12:00:00+00:00",
            "status": "failed" if n in failed else "succeeded",
            "failed_step": failed.get(n),
        }
        for n in range(-7, 7)
        if n not in missing
    ]


def counts(last: int = 1000) -> tuple[dict, dict]:
    settled = WEEK - timedelta(days=21)
    weeks = [settled - timedelta(weeks=n) for n in range(13)]
    weekly = {w: {"complaints": 1000, "timely": 0.99} for w in weeks}
    weekly[settled] = {"complaints": last, "timely": 0.98}
    families = {w: {"Credit reporting": 900, "Mortgage": 100} for w in weeks}
    families[settled] = {"Credit reporting": last - 100, "Mortgage": 100}
    return weekly, families


def built(history: list[dict] | None = None, last: int = 1000, actions: Any = ()) -> dict:
    return review.build(WEEK, runs() if history is None else history, *counts(last), actions)


def text_of(week: dict, name: str) -> str:
    return next(f["text"] for f in week["facts"] if f["id"] == name)


def form(**changes: Any) -> dict[str, Any]:
    point = {"text": "7 of 7 pipeline runs succeeded.", "facts": ["runs"]}
    return {
        "headline": {"text": "The CFPB received 1,000 complaints.", "facts": ["volume"]},
        "points": [point, point],
        "watch": [{"text": "Whether the count changes.", "facts": ["volume"]}],
        **changes,
    }


def model(answers: list[dict[str, Any]]) -> httpx.Client:
    def serve(request: httpx.Request) -> httpx.Response:
        content = json.dumps(answers.pop(0))
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    return httpx.Client(base_url="http://model.test/v1", transport=httpx.MockTransport(serve))


def test_the_counts_come_from_the_newest_complete_week():
    week = built()
    # the week of 7 December ends 21 days after Sunday 22 November, the last complete day
    assert "from November 16 to November 22" in text_of(week, "volume")
    assert "1,000 complaints" in text_of(week, "volume")


@pytest.mark.parametrize(
    ("week", "main"),
    [
        (built(), "volume"),
        (built(runs({2: "build"})), "failed_run_1"),
        (built(runs({5: "api", 6: "api"}), last=2000), "freshness"),
        (built(runs(missing=(1,))), "missed_days"),
        (built(last=1300), "usual_range"),
        (built(last=1200), "volume"),  # 20% is the limit, not past it
        (built(actions=[(date(2026, 12, 9), "Ada Lending", "https://x.test")]), "actions"),
        (built(actions=[(date(2026, 12, 14), "Ada Lending", "https://x.test")]), "volume"),
    ],
)
def test_code_picks_the_main_fact_in_a_fixed_order(week: dict, main: str):
    assert week["main"] == main


def test_the_first_week_doesnt_count_days_before_the_first_run_as_missed():
    first = [r for r in runs() if r["finished_at"] >= "2026-12-10"]
    assert "missed_days" not in {f["id"] for f in built(first)["facts"]}


def test_without_enough_earlier_weeks_the_counts_are_left_out():
    week = review.build(WEEK, runs(), {}, {}, [])
    assert {f["id"] for f in week["facts"]} == {"runs", "freshness", "actions"}
    assert week["main"] == "runs"


@pytest.mark.parametrize(
    ("text", "fact", "wrong"),
    [
        ("Complaints rose 1.2% to 182,408.", "Complaints rose 1.2%: 182,408.", []),
        ("Complaints rose 12%.", "Complaints rose 1.2%.", ["number not in its facts: 12"]),
        ("The first time in twelve weeks.", "A usual week.", ["number not in its facts: 12"]),
        ("Complaints increased.", "Complaints fell 3.0%.", ["says rise"]),
        ("Complaints dropped.", "Complaints rose 3.0%.", ["says fall"]),
        ("All well [runs].", "All well.", ["a fact id is written"]),
    ],
)
def test_a_sentence_is_checked_against_the_facts_it_cites(text: str, fact: str, wrong: list[str]):
    found = review.problems(text, [fact])
    assert len(found) == len(wrong)
    assert all(f.startswith(w) for f, w in zip(found, wrong, strict=True))


def test_a_rejected_draft_is_written_again():
    bad = form(headline={"text": "Complaints hit 9,999.", "facts": ["volume"]})
    with model([bad, form()]) as client:
        drafted = review.draft(built(), client, "fake")
    assert (drafted["status"], drafted["attempts"]) == ("published", 2)


def test_a_draft_that_keeps_failing_is_held_back_and_its_text_not_published(tmp_path: Path):
    bad = form(headline={"text": "Complaints hit 9,999.", "facts": ["volume"]})
    with model([bad, bad, bad]) as client:
        review.write(WEEK, built(), tmp_path / "reviews", client, "fake", NOW)
    out = review.render(tmp_path / "reviews", tmp_path / "site")
    data = json.loads(out.read_text())
    jsonschema.validate(data, CONTRACT)
    assert data["reviews"][0]["text"] is None
    assert data["reviews"][0]["scorecard"]
    assert "9,999" not in out.read_text()


def test_a_headline_must_be_about_the_main_fact():
    about_runs = form(headline={"text": "All 7 pipeline runs succeeded.", "facts": ["runs"]})
    assert review.check(about_runs, built()["facts"], "volume") == [
        "the headline doesn't cite the main fact"
    ]


def test_a_published_review_is_kept_and_a_correction_is_added_to_it(tmp_path: Path):
    folder = tmp_path / "reviews"
    with model([form()]) as client:
        review.write(WEEK, built(), folder, client, "fake", NOW)
    assert review.due(runs(), folder, NOW.date()) == [date(2026, 11, 30)]
    review.correct(folder, WEEK, "The count was revised.", NOW)
    data = json.loads(review.render(folder, tmp_path / "site").read_text())
    jsonschema.validate(data, CONTRACT)
    assert data["reviews"][0]["text"]["headline"]["text"] == "The CFPB received 1,000 complaints."
    assert data["reviews"][0]["corrections"] == [
        {"date": "2026-12-14", "text": "The count was revised."}
    ]


def test_a_text_changed_after_its_checks_is_held_back(tmp_path: Path):
    folder = tmp_path / "reviews"
    with model([form()]) as client:
        saved = review.write(WEEK, built(), folder, client, "fake", NOW)
    saved["headline"]["text"] = "The CFPB received 5,000 complaints."
    review.save(folder, saved)
    data = json.loads(review.render(folder, tmp_path / "site").read_text())
    assert data["reviews"][0]["text"] is None


def test_a_week_is_due_once_it_is_over():
    assert review.due(runs(), Path("none"), date(2026, 12, 13)) == [date(2026, 11, 30)]
    assert review.due(runs(), Path("none"), date(2026, 12, 14)) == [date(2026, 11, 30), WEEK]


def test_the_step_never_fails_the_run_without_a_warehouse_or_a_model(
    tmp_path: Path, monkeypatch, capsys
):
    data = tmp_path / "data"
    (data / "runs").mkdir(parents=True)
    lines = [json.dumps({"run_id": str(n), "steps": [], **r}) for n, r in enumerate(runs())]
    (data / "runs" / "history.jsonl").write_text("\n".join(lines) + "\n")
    monkeypatch.setattr(paths, "DATA_DIR", data)
    monkeypatch.setattr(paths, "REVIEWS", data / "reviews")
    monkeypatch.setattr(paths, "WAREHOUSE", data / "warehouse.duckdb")
    args = argparse.Namespace(endpoint="http://127.0.0.1:9/v1", out=tmp_path / "site", correct=None)
    assert cli.run_review(args) == 0
    assert "trying again next run" in capsys.readouterr().out
    assert json.loads((tmp_path / "site" / "reviews.json").read_text()) == {"reviews": []}


def test_a_week_without_any_run_is_reviewed_too():
    history = [r for r in runs() if r["finished_at"] < "2026-12-01"]  # only Monday 30 November
    assert review.due(history, Path("none"), NOW.date()) == [date(2026, 11, 30), WEEK]
    week = built(history)
    assert text_of(week, "runs") == "No pipeline run finished from December 7 to December 13."
    assert week["main"] == "freshness"


@pytest.mark.parametrize(
    ("status", "step", "ready"),
    [
        ("succeeded", None, True),
        ("failed", "publish", True),
        ("failed", "build", False),  # dbt builds in place: failed rows are in the warehouse
        ("failed", "fetch", False),  # the run before may have failed at build
    ],
)
def test_numbers_come_only_from_data_that_passed_its_tests(status, step, ready):
    assert review.warehouse_ready([{"status": status, "failed_step": step}]) is ready
    assert not review.warehouse_ready([])


def test_a_strange_answer_from_the_model_leaves_the_week_for_the_next_run(
    tmp_path: Path, monkeypatch, capsys
):
    (tmp_path / "runs").mkdir()
    lines = [json.dumps({"run_id": str(n), "steps": [], **r}) for n, r in enumerate(runs())]
    (tmp_path / "runs" / "history.jsonl").write_text("\n".join(lines) + "\n")
    monkeypatch.setattr(paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(paths, "REVIEWS", tmp_path / "reviews")
    monkeypatch.setattr(
        cli.duckdb, "connect", lambda *_, **__: contextlib.nullcontext()
    )  # never queried
    monkeypatch.setattr("grumble.metrics.SemanticLayer", lambda *_: None)
    monkeypatch.setattr(review, "from_warehouse", lambda *_: (*counts(), []))
    odd = httpx.MockTransport(lambda _: httpx.Response(200, json={"data": []}))
    client = httpx.Client(base_url="http://model.test/v1", transport=odd)
    monkeypatch.setattr(httpx, "Client", lambda **_: client)
    args = argparse.Namespace(endpoint="http://model.test/v1", out=tmp_path / "s", correct=None)
    assert cli.run_review(args) == 0
    assert "trying again next run" in capsys.readouterr().out
    assert (tmp_path / "s" / "reviews.json").exists()
