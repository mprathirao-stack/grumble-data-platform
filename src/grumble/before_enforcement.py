"""Do complaints against a company rise before the CFPB acts against it? (#36)

An event study with a comparison group (difference in differences). For each enforcement action
matched to complaint companies, the company's complaints in the year before the filing are
compared with its own baseline year (24 to 13 months before), and that change is compared with
the same change for peer companies: companies never named in an action, about the same size in
the baseline year, over the same calendar months. A company's complaints are summed over every
complaint name matched to the action, since one company can appear under several names over the
years. Working on log counts against peers in the same months is the same as comparing the
company's share of all complaints: the total cancels.

The result is a correlation in either direction, never proof: the CFPB may act on complaints,
on other evidence, or both, and companies change names, merge or wind down.
"""

import math
import random
import statistics
from dataclasses import dataclass
from datetime import date
from typing import Any

import duckdb

BEFORE = 24  # months of history needed before the filing
AFTER = 12  # months needed after it
MIN_BASELINE = 50  # complaints in the baseline year; fewer gives ratios that are mostly noise
PEER_RANGE = (0.5, 2.0)  # a peer's baseline is between half and twice the company's
MIN_PEERS = 5
RESAMPLES = 2000
SEED = 36

BASELINE = range(-24, -12)  # months relative to the filing month
YEAR_BEFORE = range(-12, 0)
YEAR_AFTER = range(1, 13)  # the filing month itself is in neither year


def month_index(d: date) -> int:
    return d.year * 12 + d.month - 1


def month_date(i: int) -> date:
    return date(i // 12, i % 12 + 1, 1)


@dataclass(frozen=True)
class Action:
    """An enforcement action and every complaint company matched to it."""

    action_id: str
    title: str
    url: str
    filed_on: date
    company_keys: tuple[str, ...]
    company_name: str  # the matched name with the most complaints


class Counts:
    """Complaints per company and month, with running totals so any window sums at once."""

    def __init__(self, rows: list[tuple[str, date, int]]):
        self.first = min(month_index(m) for _, m, _ in rows)
        self.last = max(month_index(m) for _, m, _ in rows)
        width = self.last - self.first + 1
        monthly: dict[str, list[int]] = {}
        for company, month, n in rows:
            monthly.setdefault(company, [0] * width)[month_index(month) - self.first] += n
        self.monthly = monthly
        self.running: dict[str, list[int]] = {}
        for company, values in monthly.items():
            total, run = 0, [0]
            for v in values:
                total += v
                run.append(total)
            self.running[company] = run

    def month(self, company: str, m: int) -> int:
        values = self.monthly.get(company)
        return values[m - self.first] if values and self.first <= m <= self.last else 0

    def months_total(self, companies: tuple[str, ...], m: int) -> int:
        return sum(self.month(c, m) for c in companies)

    def windows_total(self, companies: tuple[str, ...], filed: int, months: range) -> int:
        return sum(self.window(c, filed, months) for c in companies)

    def window(self, company: str, filed: int, months: range) -> int:
        run = self.running.get(company)
        if run is None:
            return 0
        lo = max(filed + months.start, self.first) - self.first
        hi = min(filed + months.stop - 1, self.last) - self.first + 1
        return run[hi] - run[lo] if hi > lo else 0


@dataclass(frozen=True)
class Event:
    action: Action
    baseline: int  # the company's complaints in the baseline year
    peers: tuple[str, ...]
    before: float  # log change against peers, the year before vs the baseline year
    after: float  # the same for the year after
    curve: tuple[float | None, ...]  # each month from -24 to +12, against the baseline average


def log_change(company: float, company_base: float, peers: float, peers_base: float) -> float:
    """The company's log change minus its peers'. The company's counts get 1 added, so a month
    or year with no complaints shows as a large fall instead of an error. Peers are pooled, so
    their counts are not zero in practice."""
    return math.log((company + 1) / (company_base + 1)) - math.log(peers / peers_base)


def study_events(
    counts: Counts, actions: list[Action], last_full_month: int
) -> tuple[list[Event], dict[str, int]]:
    """Measure every action that has the history, size and peers the method needs; count the
    rest by the reason they were left out."""
    acted = {c for a in actions for c in a.company_keys}  # named in any action, at any time
    candidates = [c for c in counts.monthly if c not in acted]
    left_out = {"window": 0, "small": 0, "few_peers": 0}
    events: list[Event] = []
    for a in actions:
        filed = month_index(a.filed_on)
        if filed + BASELINE.start < counts.first or filed + YEAR_AFTER.stop - 1 > last_full_month:
            left_out["window"] += 1
            continue
        base = counts.windows_total(a.company_keys, filed, BASELINE)
        if base < MIN_BASELINE:
            left_out["small"] += 1
            continue
        lo, hi = PEER_RANGE[0] * base, PEER_RANGE[1] * base
        peers = tuple(c for c in candidates if lo <= counts.window(c, filed, BASELINE) <= hi)
        if len(peers) < MIN_PEERS:
            left_out["few_peers"] += 1
            continue

        def pooled(months: range, peers: tuple[str, ...] = peers, filed: int = filed) -> int:
            return sum(counts.window(c, filed, months) for c in peers)

        peers_base = pooled(BASELINE)
        before = log_change(
            counts.windows_total(a.company_keys, filed, YEAR_BEFORE),
            base,
            pooled(YEAR_BEFORE),
            peers_base,
        )
        after = log_change(
            counts.windows_total(a.company_keys, filed, YEAR_AFTER),
            base,
            pooled(YEAR_AFTER),
            peers_base,
        )
        curve: list[float | None] = []
        for k in range(BASELINE.start, YEAR_AFTER.stop):
            peer_month = sum(counts.month(c, filed + k) for c in peers)
            company_month = counts.months_total(a.company_keys, filed + k)
            curve.append(
                log_change(company_month, base / 12, peer_month, peers_base / 12)
                if peer_month
                else None
            )
        events.append(Event(a, base, peers, before, after, tuple(curve)))
    return events, left_out


def interval(values_by_action: dict[str, list[float]], seed: int = SEED) -> tuple[float, float]:
    """A 95% bootstrap interval for the mean, resampling actions. Values are grouped by action so
    that any measure with several values per action is resampled as a whole."""
    rng = random.Random(seed)
    actions = list(values_by_action)
    means = []
    for _ in range(RESAMPLES):
        drawn = [v for a in rng.choices(actions, k=len(actions)) for v in values_by_action[a]]
        means.append(sum(drawn) / len(drawn))
    means.sort()
    return means[int(0.025 * (RESAMPLES - 1))], means[int(0.975 * (RESAMPLES - 1))]


def as_change(log_value: float) -> float:
    """A log difference as a percentage change: 0.1 means 10% higher than the peers."""
    return round(math.exp(log_value) - 1, 4)


def summarize(values: dict[str, list[float]]) -> dict[str, Any] | None:
    flat = [v for vs in values.values() for v in vs]
    if not flat:
        return None
    low, high = interval(values)
    return {
        "mean": as_change(sum(flat) / len(flat)),
        "low": as_change(low),
        "high": as_change(high),
        "median": as_change(statistics.median(flat)),
        "rose": sum(v > 0 for v in flat),
    }


def summary(events: list[Event], left_out: dict[str, int]) -> dict[str, Any]:
    def by_action(pick) -> dict[str, list[float]]:
        out: dict[str, list[float]] = {}
        for e in events:
            value = pick(e)
            if value is not None:
                out.setdefault(e.action.action_id, []).append(value)
        return out

    curve = []
    for i, k in enumerate(range(BASELINE.start, YEAR_AFTER.stop)):
        values = by_action(lambda e, i=i: e.curve[i])
        flat = [v for vs in values.values() for v in vs]
        if not flat:
            continue
        low, high = interval(values, seed=SEED + i)
        curve.append(
            {
                "month": k,
                "change": as_change(sum(flat) / len(flat)),
                "low": as_change(low),
                "high": as_change(high),
            }
        )
    return {
        "method": {
            "baseline_months": [BASELINE.start, BASELINE.stop - 1],
            "before_months": [YEAR_BEFORE.start, YEAR_BEFORE.stop - 1],
            "after_months": [YEAR_AFTER.start, YEAR_AFTER.stop - 1],
            "min_baseline_complaints": MIN_BASELINE,
            "peer_size_range": list(PEER_RANGE),
            "resamples": RESAMPLES,
        },
        "events": len(events),
        "actions": len({e.action.action_id for e in events}),
        "left_out": left_out,
        "before": summarize(by_action(lambda e: e.before)),
        "after": summarize(by_action(lambda e: e.after)),
        "curve": curve,
        "by_event": [
            {
                "company": e.action.company_name,
                "action": e.action.title,
                "url": e.action.url,
                "filed_on": e.action.filed_on.isoformat(),
                "baseline_complaints": e.baseline,
                "peers": len(e.peers),
                "before": as_change(e.before),
                "after": as_change(e.after),
            }
            for e in sorted(events, key=lambda e: e.before)
        ],
    }


def load(con: duckdb.DuckDBPyConnection) -> tuple[Counts, list[Action], int]:
    rows = con.sql(
        "select company_key, month_start, complaints from gold.agg_company_month"
    ).fetchall()
    counts = Counts(rows)
    matched: dict[str, list[tuple[str, str]]] = {}
    details: dict[str, tuple[str, str, date]] = {}
    for action_id, title, url, filed_on, company_key, company_name in con.sql(
        """
        select a.action_id, a.action_title, a.url, a.filed_on, b.company_key, b.company_name
        from gold.bridge_enforcement_companies as b
        join gold.fct_enforcement_actions as a using (action_id)
        where a.filed_on is not null
        order by a.filed_on, a.action_id, b.company_key
        """
    ).fetchall():
        matched.setdefault(action_id, []).append((company_key, company_name))
        details[action_id] = (title, url, filed_on)

    def complaints(key: str) -> int:
        run = counts.running.get(key)
        return run[-1] if run else 0

    actions = [
        Action(
            action_id,
            *details[action_id],
            tuple(k for k, _ in pairs),
            max(pairs, key=lambda p: complaints(p[0]))[1],
        )
        for action_id, pairs in matched.items()
    ]
    return counts, actions, counts.last - 1  # the newest month is still arriving


def run(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    counts, actions, last_full = load(con)
    events, left_out = study_events(counts, actions, last_full)
    result = summary(events, left_out)
    result["matched_actions"] = len(actions)
    result["through"] = month_date(last_full).isoformat()
    return result
