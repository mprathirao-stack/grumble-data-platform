"""The study of complaints before enforcement actions (#36), on small made-up companies where the
right answer is known."""

import math
from datetime import date

import pytest

from grumble import before_enforcement as be

START = be.month_index(date(2015, 1, 1))
FILED = date(2018, 1, 15)  # 36 months after START, so 24 before and 12 after all fit
F = be.month_index(FILED)


def monthly(company: str, per_month, months: int = 60) -> list[tuple[str, date, int]]:
    """per_month(k) gives complaints k months from the filing month."""
    return [(company, be.month_date(START + i), per_month(START + i - F)) for i in range(months)]


def peers(n: int = 6, per_month: int = 10) -> list[tuple[str, date, int]]:
    return [r for i in range(n) for r in monthly(f"peer{i}", lambda k: per_month)]


def action(company: str = "acme", filed: date = FILED, *more: str) -> be.Action:
    return be.Action(
        f"{company}-{filed}", "Acme consent order", "https://example.org/a1", filed,
        (company, *more), "Acme",
    )  # fmt: skip


def run(rows, actions):
    counts = be.Counts(rows)
    return be.study_events(counts, actions, counts.last)


def test_a_company_that_doubles_before_the_filing_shows_a_rise_against_flat_peers():
    rows = monthly("acme", lambda k: 20 if -12 <= k < 0 else 10) + peers()
    events, _ = run(rows, [action()])
    (event,) = events
    assert be.as_change(event.before) == pytest.approx((20 * 12 + 1) / (10 * 12 + 1) - 1, abs=1e-3)
    assert event.after == pytest.approx(0, abs=0.01)


def test_growth_shared_with_peers_is_not_a_rise():
    def grows(k: int) -> int:
        return 10 if k < -12 else 30

    rows = monthly("acme", grows) + [r for i in range(6) for r in monthly(f"peer{i}", grows)]
    (event,), _ = run(rows, [action()])
    assert abs(event.before) < 0.01  # the company tripled, and so did everyone like it


def test_peers_are_never_named_in_an_action_and_must_be_about_the_same_size():
    rows = (
        monthly("acme", lambda k: 10)
        + monthly("other-acted", lambda k: 10)
        + monthly("giant", lambda k: 1000)
        + peers()
    )
    actions = [action(), action("other-acted")]
    events, _ = run(rows, actions)
    for e in events:
        assert set(e.peers) == {f"peer{i}" for i in range(6)}


def test_actions_without_enough_history_size_or_peers_are_counted_not_studied():
    rows = monthly("acme", lambda k: 10) + monthly("tiny", lambda k: 1) + peers(n=3)
    early = action(filed=date(2016, 1, 1))  # only 12 months of history before it
    _, left_out = run(rows, [early, action("tiny"), action()])
    assert left_out == {"window": 1, "small": 1, "few_peers": 1}


def test_a_company_that_stops_receiving_complaints_shows_a_large_fall_not_an_error():
    rows = monthly("acme", lambda k: 10 if k < -12 else 0) + peers()
    (event,), _ = run(rows, [action()])
    assert be.as_change(event.before) < -0.95


def test_the_interval_resamples_whole_actions_and_is_repeatable():
    values = {"a": [0.1, 0.1], "b": [0.3], "c": [-0.2]}
    low, high = be.interval(values)
    assert (low, high) == be.interval(values)
    assert -0.2 - 1e-9 <= low <= high <= 0.3 + 1e-9  # within the lowest and highest action


def test_the_summary_reports_mean_median_rises_and_every_event():
    rows = monthly("acme", lambda k: 20 if -12 <= k < 0 else 10) + peers()
    events, left_out = run(rows, [action()])
    result = be.summary(events, left_out)
    assert result["events"] == 1 and result["actions"] == 1
    assert result["before"]["rose"] == 1
    assert result["before"]["mean"] == result["before"]["median"]
    assert len(result["curve"]) == 37  # months -24 to +12
    assert result["by_event"][0]["company"] == "Acme"
    month_before = result["curve"][23]  # the curve runs from month -24, so this is month -1
    assert month_before["month"] == -1
    assert math.isclose(month_before["change"], 21 / 11 - 1, abs_tol=1e-3)


def test_with_no_qualifying_action_the_summary_says_so_instead_of_failing():
    result = be.summary([], {"window": 0, "small": 2, "few_peers": 0})
    assert result["events"] == 0
    assert result["before"] is None and result["after"] is None and result["curve"] == []


def test_a_company_whose_complaints_move_to_a_new_name_is_counted_under_both():
    old_name = monthly("acme-old", lambda k: 10 if k < -6 else 0)
    new_name = monthly("acme-new", lambda k: 0 if k < -6 else 10)
    rows = old_name + new_name + peers()
    (event,), _ = run(rows, [action("acme-old", FILED, "acme-new")])
    assert abs(event.before) < 0.01  # 10 a month throughout, under one name or the other
