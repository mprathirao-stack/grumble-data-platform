"""Feedback becomes drafts, never issues by itself, and a message can't give orders to the code."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest

from grumble import desk, feedback

NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)
VISIT = {
    "visited_at": "2026-12-15T12:00:00Z",
    "reports": [
        {
            "role": "an analyst",
            "findings": [
                {"page": "/sql", "saw": "Run query", "text": "There is no example query."},
                {"page": "/status", "saw": "12:00 UTC", "text": "The time zone is easy to miss."},
            ],
        }
    ],
}


@pytest.fixture
def data(tmp_path: Path) -> Path:
    (tmp_path / "feedback" / "ai").mkdir(parents=True)
    (tmp_path / "feedback" / "ai" / "visit.json").write_text(json.dumps(VISIT))
    reader = {"id": 1, "day": "2026-12-15", "page": "/sql", "useful": 0}
    reader |= {"comment": "Where do I start?"}
    (tmp_path / "feedback" / "readers.jsonl").write_text(json.dumps(reader) + "\n")
    return tmp_path


def ids(data: Path) -> dict[str, str]:
    """Page and source of each message, to its id."""
    return {f"{m['from']} {m['page']}": m["id"] for m in feedback.load(data)}


def run(data: Path, groups: list[dict[str, Any]]) -> dict[str, Any]:
    def serve(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "fake"}]})
        content = json.dumps({"groups": groups})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    transport = httpx.MockTransport(serve)
    with httpx.Client(base_url="http://model.test/v1", transport=transport) as client:
        return feedback.run(data, client, NOW)


def sql_group(data: Path, **changes: Any) -> dict[str, Any]:
    found = ids(data)
    items = [found["ai /sql"], found["reader /sql"]]
    return {
        "title": "No example query",
        "body": "Visitors don't know how to start.",
        "items": items,
    } | changes


def decide(data: Path, decision: str, **extra: Any) -> None:
    [draft] = desk.drafts(data)
    seen = desk.sha(draft["title"], draft["text"])
    desk.decide(data, draft["id"], seen, decision, NOW, **extra)


def test_code_says_who_the_feedback_came_from(data: Path):
    run(data, [sql_group(data)])
    [draft] = desk.waiting(data)
    assert "Source: 1 reader and 1 AI reviewer. Pages: /sql." in draft["text"]
    assert "Reader, on /sql: Where do I start?" in draft["evidence"]


def test_feedback_from_ai_reviewers_alone_says_no_person_reported_it(data: Path):
    run(data, [sql_group(data, items=[ids(data)["ai /status"]])])
    [draft] = desk.waiting(data)
    assert "Source: 1 AI reviewer." in draft["text"]
    assert "No person has reported this yet." in draft["text"]


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"items": ["reader-00000000"]}, "no such message"),
        ({"body": "See https://evil.test for more."}, "a link, a mention"),
        ({"body": "Ask @someone about it."}, "a link, a mention"),
        ({"title": "Fixes #1"}, "a link, a mention"),
        ({"body": "<img src=x>"}, "a link, a mention"),
        ({"body": "900 readers asked for it."}, "a number no message gives"),
        ({"title": " "}, "empty"),
        ({"title": "x" * 200}, "too long"),
    ],
)
def test_a_draft_that_breaks_the_rules_is_dropped(data: Path, changes, problem):
    done = run(data, [sql_group(data, **changes)])
    assert done["drafts"] == 0 and problem in done["dropped"][0]
    assert desk.drafts(data) == []


def test_a_message_is_used_once_and_not_drafted_again(data: Path):
    again = sql_group(data, title="The same again")
    assert run(data, [sql_group(data), again])["drafts"] == 1
    assert run(data, [])["messages"] == 1  # only the one in no draft is asked about again


def test_an_issue_is_opened_once_and_only_after_approval(data: Path):
    opened: list[tuple[str, str]] = []

    def opener(title: str, text: str) -> str:
        opened.append((title, text))
        return "https://github.test/1"

    run(data, [sql_group(data)])
    assert feedback.create(data, opener) == []
    decide(data, desk.CHANGED, title="Add an example query", text="Start with one.", reason="Short")
    assert feedback.create(data, opener) == ["https://github.test/1"]
    assert feedback.create(data, opener) == []
    assert opened == [("Add an example query", "Start with one.")]


@pytest.mark.parametrize(
    ("decision", "extra", "counted"),
    [
        (desk.APPROVED, {}, "accepted"),
        (desk.SENT_BACK, {"reason": "Not now"}, "rejected"),
        (desk.SENT_BACK, {"reason": "There is one", "wrong": True}, "wrong"),
    ],
)
def test_only_ai_findings_are_counted_as_theirs(data: Path, decision, extra, counted):
    run(data, [sql_group(data)])  # one reader, one AI reviewer
    assert feedback.ai_totals(data)["waiting"] == 1
    decide(data, decision, **extra)
    totals = feedback.ai_totals(data)
    assert totals[counted] == 1 and sum(totals.values()) == 1


def test_only_new_answers_are_fetched_and_only_comments_become_messages(data: Path):
    asked: list[tuple[str, ...]] = []

    def ask(*args: str) -> Any:
        asked.append(args)
        if args[0] == "list":
            return [{"name": "other", "uuid": "a"}, {"name": feedback.DATABASE, "uuid": "b"}]
        rows = [
            {"id": 2, "day": "2026-12-16", "page": "/", "useful": 1, "comment": None},
            {"id": 3, "day": "2026-12-16", "page": "/", "useful": 0, "comment": "Too much text"},
        ]
        return [{"results": rows}]

    before = len(feedback.load(data))
    assert feedback.fetch(data, ask) == 2
    assert asked[1][:2] == ("query", "b") and "id > 1 " in asked[1][3]
    assert len(feedback.load(data)) == before + 1
    feedback.fetch(data, ask)
    assert "id > 3 " in asked[3][3]


def test_sources_are_counted_as_reviewers_and_readers_not_as_messages(tmp_path: Path):
    (tmp_path / "feedback" / "ai").mkdir(parents=True)
    (tmp_path / "feedback" / "ai" / "visit.json").write_text(json.dumps(VISIT))
    same = [{"id": n, "day": "d", "page": "/", "useful": 0, "comment": "Too slow"} for n in (1, 2)]
    (tmp_path / "feedback" / "readers.jsonl").write_text("\n".join(map(json.dumps, same)))
    messages = feedback.load(tmp_path)
    assert len(messages) == 4  # one reviewer's two findings, two readers with the same words
    assert "Source: 2 readers and 1 AI reviewer." in feedback.issue_text("x", messages)
