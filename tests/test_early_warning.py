"""The early-warning signal and its backtest (#56), on small made-up histories."""

from datetime import date

from grumble import early_warning as ew
from grumble.before_enforcement import Action, month_date, month_index

START = month_index(date(2020, 1, 1))


def history(company: dict[str, list[int]], others: int = 1000, months: int = 48):
    """Rows for each company's monthly complaints, plus a steady 'others' company."""
    rows = []
    for m in range(months):
        when = month_date(START + m)
        rows.append(("others", when, others))
        for key, values in company.items():
            rows.append((key, when, values[m] if m < len(values) else values[-1]))
    return rows


def action(key: str, months_after_start: int) -> Action:
    filed = month_date(START + months_after_start)
    return Action(f"act-{key}", key.title(), "https://example.com", filed, (key,), key)


def test_the_signal_compares_recent_share_with_the_year_before():
    # 20 a month for 15 months, then 60: the share triples (others stay at 1,000)
    shares = ew.Shares(history({"ada": [20] * 15 + [60] * 33}))
    s = shares.signal("ada", START + 17)  # recent window: months 15-17, baseline: months 3-14
    assert s is not None
    assert (s.recent, s.baseline) == (180, 240)
    assert abs(s.ratio - (180 / 3180) / (240 / 12240)) < 1e-9


def test_too_few_complaints_give_no_signal():
    shares = ew.Shares(history({"rex": [5] * 48}))
    assert shares.signal("rex", START + 20) is None  # 15 in 3 months, under 50
    assert shares.signal("rex", START + 5) is None  # not yet 15 months of history


def test_an_alert_fires_once_then_waits_out_the_cooldown():
    shares = ew.Shares(history({"ada": [20] * 15 + [60] * 33}))
    found, eligible = ew.alerts(shares, START + 14, START + 47)
    # at month 15 only one of the 3 recent months is high (ratio 1.6); at 16 it fires, and while it
    # stays on, no new alert is raised
    assert [month_date(s.month) for s in found] == [month_date(START + 16)]
    assert START + 15 in eligible["ada"]


def test_backtest_counts_hits_lead_time_and_precision():
    # ada jumps at month 30 (alert at 31) and faces an action at month 45; rex is steady and faces
    # one at month 50. Both have 24 watchable months before them (signals start at month 14).
    shares = ew.Shares(history({"ada": [20] * 30 + [60] * 40, "rex": [40] * 70}, months=70))
    out = ew.backtest(shares, [action("ada", 45), action("rex", 50)], START + 69)
    assert out is not None
    assert (out["actions"], out["hits"]) == (2, 1)
    assert out["lead_months"]["median"] == 14  # month 31 to month 45
    assert [m["company"] for m in out["missed"]] == ["rex"]
    assert (out["alerts"], out["alerts_followed"]) == (1, 1)
    assert out["base_rate"] < 1


def test_backtest_needs_enough_history():
    shares = ew.Shares(history({"ada": [20] * 20}, months=20))
    assert ew.backtest(shares, [action("ada", 18)], START + 19) is None
