"""The late-response model (#40), on a small synthetic warehouse."""

from datetime import date, timedelta

import duckdb
import numpy as np
import polars as pl
import pytest

from grumble import late_response as lr


def test_periods_are_three_back_to_back_blocks_of_whole_months():
    p = lr.Periods.ending(date(2026, 9, 1))
    assert p.test == (date(2026, 6, 1), date(2026, 10, 1))
    assert p.validation == (date(2026, 2, 1), date(2026, 6, 1))
    assert p.train == (date(2025, 10, 1), date(2026, 2, 1))
    assert lr.add_months(date(2026, 1, 1), -13) == date(2024, 12, 1)


def warehouse(rows: list[tuple]) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("create schema gold")
    con.execute(
        "create table gold.dim_product"
        " (product_key varchar, product_family varchar, product varchar)"
    )
    con.execute("insert into gold.dim_product values ('p1', 'Mortgage', 'Mortgage')")
    con.execute(
        """
        create table gold.fct_complaints (
            complaint_id bigint, date_received date, company_key varchar, product_key varchar,
            sub_product varchar, issue varchar, sub_issue varchar, state varchar,
            submitted_via varchar, is_older_american boolean, is_servicemember boolean,
            days_to_company integer, is_in_progress boolean, is_timely boolean)
        """
    )
    con.executemany(
        "insert into gold.fct_complaints values"
        " (?, ?, ?, 'p1', ?, 'Issue', null, ?, 'Web', false, false, 0, ?, ?)",
        rows,
    )
    return con


def synthetic(months: int = 18, per_day: int = 120) -> duckdb.DuckDBPyConnection:
    """Ada Lending answers on time; Rex Servicing falls behind from its eighth month on, and stays
    behind. The last month is still mostly in progress."""
    rng = np.random.default_rng(3)
    start = date(2025, 1, 1)
    rows, cid = [], 0
    for day in range((lr.add_months(start, months) - start).days):
        d = start + timedelta(days=day)
        month = (d.year - 2025) * 12 + d.month - 1
        for _ in range(per_day):
            cid += 1
            company = "Rex Servicing" if rng.random() < 0.2 else "Ada Lending"
            behind = company == "Rex Servicing" and month >= 7
            late = rng.random() < (0.4 if behind else 0.002)
            in_progress = month == months - 1 and rng.random() < 0.5
            rows.append(
                (
                    cid,
                    d,
                    company,
                    "Loan" if rng.random() < 0.5 else "Line",
                    "IL",
                    in_progress,
                    in_progress or not late,
                )
            )
    return warehouse(rows)


def test_the_last_final_month_stops_at_the_first_month_still_in_progress():
    con = synthetic(months=6, per_day=4)
    assert lr.last_final_month(con) == date(2025, 5, 1)


def test_rare_unseen_and_blank_values_share_one_code():
    train = pl.DataFrame(
        {c: ["a"] * 60 for c in lr.CATEGORIES}
        | {n: [0] * 60 for n in lr.NUMBERS}
        | {"recent_n": [0] * 60, "recent_late": [0] * 60, "late": [0] * 59 + [1]}
    ).with_columns(company=pl.Series(["Ada Lending"] * 55 + ["Rex Servicing"] * 5))
    encoder = lr.Encoder(train)
    assert encoder.codes["company"] == {"Ada Lending": 0}  # Rex has under 50 complaints
    assert encoder.codes["state"] == {}  # 60 is under the 200 other categories need
    other = train.head(3).with_columns(company=pl.Series(["Ada Lending", "Rex Servicing", None]))
    assert encoder.matrix(other)[:, 0].tolist() == [0, 1, 1]


def test_the_recent_rate_is_pulled_toward_the_overall_rate_when_there_were_few_complaints():
    frame = pl.DataFrame({"recent_n": [0, 50, 5000], "recent_late": [0, 25, 2500]})
    rate = lr.recent_rate(frame, overall=0.01)
    assert rate[0] == pytest.approx(0.01)
    assert rate[1] == pytest.approx((25 + 0.5) / 100)
    assert rate[2] == pytest.approx(0.5, abs=0.01)


def test_reliability_groups_complaints_by_predicted_risk():
    late = np.array([0, 0, 1, 1])
    risk = np.array([0.0001, 0.0002, 0.6, 1.0])
    bands = lr.reliability(late, risk)
    assert [(b["low"], b["complaints"], b["actual"]) for b in bands] == [
        (0.0, 2, 0.0),
        (0.5, 2, 1.0),
    ]


def test_the_model_learns_a_company_falling_behind_and_beats_or_matches_the_baseline():
    con = synthetic()
    result = lr.evaluate(con)
    assert result is not None
    # 18 months from January 2025; June 2026 is still in progress, so the test is Feb to May
    assert result["periods"]["test"] == {"from": "2026-02", "to": "2026-05"}
    test = result["test"]
    assert test["late"] > 0
    model, baseline = test["model"], test["baseline"]
    # within Rex, lateness is a 40% coin toss, so ranking Rex first is the best possible: an average
    # precision near 0.4 (far above the 8% of complaints that are late)
    assert model["average_precision"] > 0.35
    assert model["average_precision"] >= baseline["average_precision"] - 0.02
    assert sum(b["complaints"] for b in test["reliability"]["model"]) == test["complaints"]
    assert next(iter(result["importance"])) in {"recent_rate", "company", "recent_n"}
    # the same data gives the same result
    assert lr.evaluate(con) == result


def test_too_few_final_months_gives_no_model():
    assert lr.evaluate(synthetic(months=6, per_day=4)) is None
