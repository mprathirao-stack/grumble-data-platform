"""Written company summaries (#78): facts, the number check, rewriting and publishing, with a fake
model."""

import json
from pathlib import Path

import httpx
import pytest

from grumble import summaries

PAGE = {
    "slug": "ada-lending",
    "name": "Ada Lending, LLC",
    "months": [
        {"month": "2024-10-01", "complaints": 100, "share": 0.001, "timely": 0.9},
        {"month": "2024-11-01", "complaints": 1500, "share": 0.01, "timely": 1.0},
        {"month": "2024-12-01", "complaints": 7, "share": 0.001, "timely": None},  # incomplete
    ],
    "actions": [
        {
            "id": "a",
            "title": "Ada Lending, LLC",
            "filed_on": "2024-06-12",
            "url": "https://example.com",
            "civil_penalty_usd": 1_500_000,
            "redress_usd": None,
        }
    ],
}
BEFORE = "2024-12-01"
GOOD = (
    "Ada Lending, LLC received 1,600 complaints through November 2024, most in November 2024 "
    "(1,500). It answered 99% on time. One enforcement action, in June 2024, carried a $1.5 "
    "million civil penalty."
)
BAD = "Ada Lending, LLC received 1,650 complaints and two enforcement actions."


def model(replies: list[str]) -> httpx.Client:
    """A fake OpenAI-compatible endpoint that answers with the replies in turn."""
    calls = iter(replies)

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "fake-model"}]})
        content = next(calls)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    return httpx.Client(base_url="http://model/v1", transport=httpx.MockTransport(handle))


def test_facts_stop_at_the_last_complete_month_and_numbers_are_checked():
    facts = summaries.facts(PAGE, BEFORE)
    assert facts is not None
    assert facts["through"] == "November 2024"
    assert facts["complaints"] == "1,600"  # December is not complete
    assert facts["answered_on_time"] == "99%"  # weighted by complaints: (90 + 1500) / 1600
    assert summaries.unmatched(GOOD, facts) == []
    assert summaries.unmatched(BAD, facts) == ["1,650", "two"]
    assert summaries.facts({**PAGE, "months": PAGE["months"][2:]}, BEFORE) is None


def test_a_summary_with_a_wrong_number_is_written_again_and_only_checked_ones_are_kept(
    tmp_path: Path,
):
    pages = {"ada-lending": PAGE, "rex": {**PAGE, "slug": "rex", "name": "Rex Servicing"}}
    # Ada: wrong, then right; Rex: wrong three times
    with model([BAD, GOOD, BAD, BAD, BAD]) as client:
        counts = summaries.run(pages, BEFORE, tmp_path, client)
    assert counts == {"unchanged": 0, "written": 1, "rejected": 1, "no_complaints": 0}
    kept = json.loads((tmp_path / summaries.FILE).read_text())
    assert set(kept) == {"ada-lending"}
    assert kept["ada-lending"]["text"] == GOOD
    # unchanged facts: nothing is asked of the model again
    with model([]) as client:
        again = summaries.run({"ada-lending": PAGE}, BEFORE, tmp_path, client)
    assert again["unchanged"] == 1


def test_publishing_attaches_current_summaries_and_fails_on_a_wrong_number(tmp_path: Path):
    with model([GOOD]) as client:
        summaries.run({"ada-lending": PAGE}, BEFORE, tmp_path, client)
    page = dict(PAGE)
    assert summaries.attach({"ada-lending": page}, BEFORE, tmp_path) == 1
    assert page["summary"] == {"text": GOOD, "through": "November 2024", "model": "fake-model"}
    # a month later the facts have changed: the old summary is not shown
    later = dict(PAGE)
    assert summaries.attach({"ada-lending": later}, "2025-01-01", tmp_path) == 0
    assert later["summary"] is None
    # a stored summary whose numbers don't match its facts fails the build
    stored = json.loads((tmp_path / summaries.FILE).read_text())
    stored["ada-lending"]["text"] = BAD
    (tmp_path / summaries.FILE).write_text(json.dumps(stored))
    with pytest.raises(summaries.SummaryMismatch):
        summaries.attach({"ada-lending": dict(PAGE)}, BEFORE, tmp_path)


def test_a_company_is_named_in_actions_rather_than_facing_them():
    assert (
        summaries.neutral("Rex Bank answered 100% on time and faces 2 enforcement actions.")
        == "Rex Bank answered 100% on time and has been named in 2 enforcement actions."
    )
    assert summaries.neutral("It has faced 1 enforcement action.") == (
        "It has been named in 1 enforcement action."
    )
    assert summaries.neutral("It faced delays.") == "It faced delays."
