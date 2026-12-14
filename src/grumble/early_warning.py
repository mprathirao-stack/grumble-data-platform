"""An early-warning signal, backtested against enforcement actions (#56).

The signal: a company's share of complaints over the last 3 months is at least twice its share in
the 12 months before, with at least 50 complaints in the 3 months and 12 in the 12 (so a baseline
exists). Shares are of all complaints except the three credit bureaus', whose growth would
otherwise swamp every other company's share. Each company is a complaint name.

An alert is the first month the signal fires after at least 12 months without it. The backtest
asks, for alerts and actions far enough in the past that 24 months of outcome are known:

- hit rate: the share of enforcement actions with an alert for one of their companies in the 24
  months before the filing, and how many months ahead the first one came;
- precision: the share of alerts followed by an action against that company within 24 months,
  against the same share for every company-month that could have fired (the base rate).

A rise in complaints is not evidence of wrongdoing; this measures whether it tends to come before an
action, not whether a company deserves one. No list of companies whose signal is on now is
published: the backtest shows the signal does not foreshadow actions, so such a list would suggest
a forecast the data does not support (decision D26).
"""

import statistics
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import Any

import duckdb

from grumble import stats
from grumble.before_enforcement import Action, month_date, month_index

RECENT = 3  # months in the recent window
BASELINE = 12  # months in the baseline window, just before the recent one
RATIO = 2.0  # recent share at least this many times the baseline share
MIN_RECENT = 50  # complaints in the recent window
MIN_BASELINE = 12  # complaints in the baseline window
COOLDOWN = 12  # months without firing before a new alert
HORIZON = 24  # months an action may follow an alert (and an alert may precede an action)


@dataclass(frozen=True)
class Signal:
    company_key: str
    month: int  # month_index of the last month of the recent window
    recent: int
    baseline: int
    ratio: float  # recent share over baseline share


class Shares:
    """Monthly complaints per company and in total, with running sums for any window."""

    def __init__(self, rows: list[tuple[str, date, int]]):
        self.first = min(month_index(m) for _, m, _ in rows)
        self.last = max(month_index(m) for _, m, _ in rows)
        width = self.last - self.first + 1
        monthly: dict[str, list[int]] = defaultdict(lambda: [0] * width)
        totals = [0] * width
        for company, m, n in rows:
            monthly[company][month_index(m) - self.first] += n
            totals[month_index(m) - self.first] += n
        self.running = {c: _running(v) for c, v in monthly.items()}
        self.total = _running(totals)

    def window(self, run: list[int], end: int, months: int) -> int:
        """The sum over the `months` months ending at month `end` (inclusive)."""
        hi = end - self.first + 1
        lo = hi - months
        return run[hi] - run[lo] if lo >= 0 and hi <= len(run) - 1 else 0

    def signal(self, company: str, end: int) -> Signal | None:
        """The signal for a company in a month, when the company is big enough to judge."""
        run = self.running.get(company)
        if run is None:
            return None
        recent = self.window(run, end, RECENT)
        base = self.window(run, end - RECENT, BASELINE)
        if recent < MIN_RECENT or base < MIN_BASELINE:
            return None
        recent_share = recent / self.window(self.total, end, RECENT)
        base_share = base / self.window(self.total, end - RECENT, BASELINE)
        return Signal(company, end, recent, base, recent_share / base_share)


def _running(values: list[int]) -> list[int]:
    out, total = [0], 0
    for v in values:
        total += v
        out.append(total)
    return out


def alerts(
    shares: Shares, start: int, end: int, ratio: float = RATIO
) -> tuple[list[Signal], dict[str, list[int]]]:
    """Alerts from month start to end, and every month each company could have fired (it was big
    enough to judge), for the base rate."""
    found: list[Signal] = []
    eligible: dict[str, list[int]] = defaultdict(list)
    for company in shares.running:
        last_fired = None
        for m in range(start, end + 1):
            s = shares.signal(company, m)
            if s is None:
                continue
            eligible[company].append(m)
            if s.ratio >= ratio:
                if last_fired is None or m - last_fired > COOLDOWN:
                    found.append(s)
                last_fired = m
    return found, eligible


def backtest(
    shares: Shares, actions: list[Action], last_full: int, ratio: float = RATIO
) -> dict[str, Any] | None:
    """Hit rate, lead time, precision and lift over the base rate; None with too little history."""
    first_signal = shares.first + RECENT + BASELINE - 1
    outcome_known = last_full - HORIZON  # alerts up to here have 24 months of outcome
    if outcome_known < first_signal:
        return None
    found, eligible = alerts(shares, first_signal, last_full, ratio)

    action_months: dict[str, list[int]] = defaultdict(list)
    for a in actions:
        for key in a.company_keys:
            action_months[key].append(month_index(a.filed_on))

    def followed(company: str, m: int) -> bool:
        return any(m < f <= m + HORIZON for f in action_months.get(company, []))

    # actions whose 24 months before could all have been watched
    studied = [a for a in actions if month_index(a.filed_on) - HORIZON >= first_signal]
    by_company: dict[str, list[int]] = defaultdict(list)
    for s in found:
        by_company[s.company_key].append(s.month)
    hits, missed, leads = [], [], []
    for a in studied:
        f = month_index(a.filed_on)
        before = [m for k in a.company_keys for m in by_company.get(k, []) if f - HORIZON <= m < f]
        if before:
            hits.append(a)
            leads.append(f - min(before))
        else:
            missed.append(a)

    past_alerts = [s for s in found if s.month <= outcome_known]
    good = sum(followed(s.company_key, s.month) for s in past_alerts)
    months = [(c, m) for c, ms in eligible.items() for m in ms if m <= outcome_known]
    base_good = sum(followed(c, m) for c, m in months)
    if not studied or not past_alerts or not months:
        return None
    hit_low, hit_high = stats.wilson(len(hits), len(studied))
    prec_low, prec_high = stats.wilson(good, len(past_alerts))
    lift = stats.ratio(good, len(past_alerts), base_good, len(months))
    return {
        "ratio": ratio,
        "from": month_date(first_signal).isoformat(),
        "to": month_date(outcome_known).isoformat(),
        "actions": len(studied),
        "hits": len(hits),
        "hit_rate": {"value": len(hits) / len(studied), "low": hit_low, "high": hit_high},
        "lead_months": {
            "median": statistics.median(leads) if leads else None,
            "min": min(leads, default=None),
            "max": max(leads, default=None),
        },
        "alerts": len(past_alerts),
        "alerts_followed": good,
        "precision": {"value": good / len(past_alerts), "low": prec_low, "high": prec_high},
        "base_rate": base_good / len(months),
        "lift": None
        if lift is None
        else {"value": lift.estimate, "low": lift.low, "high": lift.high},
        "missed": [
            {"action": a.title, "company": a.company_name, "filed_on": a.filed_on.isoformat()}
            for a in missed
        ],
    }


def load(con: duckdb.DuckDBPyConnection) -> tuple[Shares, int]:
    """Monthly complaints for every company but the credit bureaus, and the last full month."""
    rows = con.sql(
        """
        select m.company_key, m.month_start, m.complaints
        from gold.agg_company_month m
        join gold.dim_company c using (company_key)
        where not c.is_credit_bureau
        """
    ).fetchall()
    shares = Shares(rows)
    return shares, shares.last - 1  # the newest month is still arriving


SENSITIVITY = (1.5, 2.0, 3.0)  # other thresholds, to show the result is not an artifact of one


def run(con: duckdb.DuckDBPyConnection, actions: list[Action]) -> dict[str, Any]:
    shares, last_full = load(con)
    return {
        "month": month_date(last_full).isoformat(),
        "backtest": backtest(shares, actions, last_full),
        "sensitivity": [
            {k: v for k, v in (b or {}).items() if k != "missed"}
            for b in (backtest(shares, actions, last_full, x) for x in SENSITIVITY)
        ],
    }
