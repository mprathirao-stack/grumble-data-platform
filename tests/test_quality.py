"""The AI quality page's data: read from evals/, with every run and the misses kept."""

import json
import shutil
from pathlib import Path

import jsonschema
import pytest

from grumble import paths, quality

CONTRACT = json.loads((paths.PROJECT_ROOT / "contracts" / "quality.schema.json").read_text())


def feature(data: dict, name: str) -> dict:
    return next(f for f in data["features"] if f["id"] == name)


def test_every_feature_meets_the_contract_and_shows_a_miss_if_it_has_one(tmp_path: Path):
    data = json.loads(quality.publish(paths.EVALS, tmp_path).read_text())
    jsonschema.validate(data, CONTRACT)
    assert [f["id"] for f in data["features"]] == [
        "reviews", "ask", "answers", "search", "orders", "incidents", "themes", "feedback"
    ]  # fmt: skip
    for f in data["features"]:
        assert f["runs"]
        assert bool(f["failures"]) == (f["failures_total"] > 0)
        assert len(f["failures"]) <= quality.EXAMPLES
    assert data["not_scored"]


def test_every_run_is_kept_not_only_the_latest():
    saved = quality._lines(paths.EVALS / "ask" / "results.jsonl")
    runs = feature(quality.collect(paths.EVALS), "ask")["runs"]
    shown = [
        s["right"]
        for r in runs
        for s in r["scores"]
        if s["group"] == "held-out" and s["measure"] == "Answered right"
    ]
    assert shown == [
        r["held-out"]["answerable"]["right"] for r in reversed(saved) if "held-out" in r
    ]


def test_the_misses_agree_with_the_last_score():
    ask = feature(quality.collect(paths.EVALS), "ask")
    wrong = sum(s["total"] - s["right"] for s in ask["runs"][0]["scores"])
    assert ask["failures_total"] == wrong
    assert ask["failures"][0]["group"] == "held-out"
    answers = feature(quality.collect(paths.EVALS), "answers")
    assert answers["failures_total"] == sum(
        s["total"] - s["right"] for s in answers["runs"][0]["scores"]
    )


def test_a_missing_results_file_fails_the_build(tmp_path: Path):
    evals = tmp_path / "evals"
    shutil.copytree(paths.EVALS, evals)
    (evals / "answers" / "results.jsonl").unlink()
    with pytest.raises(FileNotFoundError):
        quality.collect(evals)


def test_a_query_form_reads_as_words():
    form = {
        "answerable": True,
        "metrics": ["complaints"],
        "group_by": ["state"],
        "filters": [{"dimension": "company", "values": ["Ada Lending", "Rex Servicing"]}],
        "start": "2025-01-01",
        "order_by": "complaints",
        "descending": False,
        "limit": 1,
    }
    assert quality.describe(form) == (
        "complaints by state; company = Ada Lending or Rex Servicing; from 2025-01-01; "
        "lowest first; top 1"
    )
    assert quality.describe({"answerable": False}) == "Said it can't be answered"
