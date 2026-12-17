"""Written company summaries (#78): facts, the number check, rewriting and publishing, with a fake
model."""

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from grumble import summaries

PAGE: dict[str, Any] = {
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
            "closed": True,
        }
    ],
}
BEFORE = "2024-12-01"
GOOD = (
    "Ada Lending, LLC received 1,600 complaints through November 2024, most in November 2024 "
    "(1,500). The busiest month was November 2024."
)
BY_CODE = (
    "Over the whole period, the CFPB marked 99% of its answers as on time. "
    "It was named in 1 CFPB enforcement action, filed in June 2024. The CFPB now lists it as "
    "expired, terminated or dismissed."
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
    assert "answered_on_time" not in facts  # code writes that sentence
    # weighted by complaints: (90 + 1500) / 1600
    assert summaries.on_time(PAGE, BEFORE) == (
        "Over the whole period, the CFPB marked 99% of its answers as on time."
    )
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
    assert page["summary"] == {
        "text": GOOD,
        "by_code": BY_CODE,
        "through": "November 2024",
        "model": "fake-model",
    }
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


def test_the_enforcement_sentence_gives_dates_and_status_and_no_amounts():
    action = PAGE["actions"][0]
    later = {**action, "filed_on": "2025-01-05", "closed": False}
    assert summaries.named_in([]) is None
    assert summaries.named_in([later]) == (
        "It was named in 1 CFPB enforcement action, filed in January 2025."
    )
    assert summaries.named_in([action, later]) == (
        "It was named in 2 CFPB enforcement actions, filed from June 2024 to January 2025. "
        "The CFPB now lists 1 of them as expired, terminated or dismissed."
    )


def test_a_rate_is_not_rounded_up_to_everything():
    assert summaries.rate(1) == "100%"
    assert summaries.rate(0.998) == "more than 99%"
    assert summaries.rate(0.001) == "less than 1%"


def test_complaints_are_about_a_company():
    assert summaries.neutral("Rex Bank has accumulated 40 complaints against it.") == (
        "Rex Bank has 40 complaints about it."
    )
