"""What people complain about (#158): which patterns are listed, and what an example may say."""

import csv
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import duckdb
import httpx
import pytest

from grumble import desk, patterns
from grumble.sample import ROOT

NOW = datetime(2026, 12, 16, tzinfo=UTC)
GOOD = "Ada got a letter from a debt collector about a bill that belonged to somebody else."


@pytest.fixture
def con() -> duckdb.DuckDBPyConnection:
    """Complaints from 2025-12-01 to 2026-12-20: two products, credit reporting, and both edges."""
    con = duckdb.connect()
    con.execute("create schema gold")
    con.execute(
        """
        create table gold.fct_complaints (date_received date, product_key int, issue varchar,
            sub_issue varchar, is_in_progress boolean, is_closed_with_relief boolean)
        """
    )
    con.execute(
        "create table gold.dim_product as select * from (values (1, 'Debt collection'),"
        " (2, 'Mortgage'), (3, 'Credit reporting')) t(product_key, product_family)"
    )
    con.execute(
        "create table gold.dim_company as select unnest(['Ada Lending, LLC', 'DISCOVER BANK',"
        " 'ONE, INC.', 'Rex Servicing Holdings, Inc.', 'Upgrade, Inc.']) as company_name"
    )
    con.execute(
        "create table gold.fct_enforcement_actions as select 'block-inc' as action_id,"
        " 'Block, Inc.' as action_title, date '2025-01-16' as filed_on, 'https://x' as url,"
        " false as is_closed"
    )

    def add(day: str, product: int, issue: str, sub: str | None, n: int, relief: int = 0) -> None:
        con.execute(
            "insert into gold.fct_complaints select ?::date, ?, ?, ?, false, i < ?"
            " from range(?) t(i)",
            [day, product, issue, sub, relief, n],
        )

    for i in range(25):  # 25 kinds in one product, each more common than anything on mortgages
        add("2026-10-15", 1, f"Debt {i:02}", "Sub", 100 - i, relief=25)
    add("2026-01-15", 2, "Escrow", None, 2)
    for i in range(7):
        add("2026-10-15", 3, f"Report {i}", "Sub", 10 - i)
    add("2025-11-01", 1, "Debt 00", "Sub", 1)  # the first day counted
    add("2025-10-31", 1, "Debt 00", "Sub", 50)  # too early
    add("2026-11-01", 1, "Debt 00", "Sub", 50)  # November is not full yet
    add("2026-12-20", 1, "Debt 00", "Sub", 1)  # the newest complaint
    con.execute("update gold.fct_complaints set is_in_progress = true where issue = 'Escrow'")
    return con


@pytest.mark.parametrize(
    ("newest", "last"),
    [("2026-12-20", "2026-10-01"), ("2026-12-21", "2026-11-01"), ("2027-01-01", "2026-11-01")],
)
def test_a_month_is_full_once_it_ended_21_days_ago(
    con: duckdb.DuckDBPyConnection, newest: str, last: str
):
    con.execute(
        "update gold.fct_complaints set date_received = ? where date_received = '2026-12-20'",
        [newest],
    )
    months = patterns.window(con)
    assert len(months) == 12 and months == sorted(months) and months[-1] == last
    ended = (date.fromisoformat(last) + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    assert (date.fromisoformat(newest) - ended).days >= 21


def test_every_product_has_a_pattern_and_the_counts_match_the_warehouse(
    con: duckdb.DuckDBPyConnection, tmp_path: Path
):
    data = patterns.build(con, tmp_path)
    other, credit = data["other"], data["credit_reporting"]
    assert data["months"][0] == "2025-11-01" and data["months"][-1] == "2026-10-01"
    assert (len(other["patterns"]), len(credit["patterns"])) == (20, 5)
    assert "Mortgage" in {p["family"] for p in other["patterns"]}  # 2 complaints, still listed
    assert {p["family"] for p in credit["patterns"]} == {"Credit reporting"}
    for part, where in ((other, "<> 3"), (credit, "= 3")):
        counted = con.execute(
            "select issue, count(*) from gold.fct_complaints where product_key "
            + where
            + " and date_received between '2025-11-01' and '2026-10-31' group by 1"
        ).fetchall()
        assert part["complaints"] == sum(n for _, n in counted)
        for p in part["patterns"]:
            assert p["complaints"] == dict(counted)[p["issue"]] == sum(p["by_month"])
    first = other["patterns"][0]
    assert first["by_month"][0] == 1 and first["by_month"][-1] == 100
    assert first["relief_share"] == round(25 / 101, 4)
    assert other["patterns"][-1]["relief_share"] is None  # every mortgage complaint is open


def test_every_paired_case_has_a_name_and_a_known_action(con: duckdb.DuckDBPyConnection):
    assert set(patterns.CASES) <= set(patterns.NAMES)
    assert len({patterns.key(label) for label in patterns.NAMES}) == len(patterns.NAMES)
    found = patterns.case(con, ("Money transfers and virtual currency", "Fraud or scam", None))
    assert found and "title" not in found and "payment app" in found["text"]
    # an action that is not in the data is left out, not linked blindly
    missing = ("Debt collection", "Attempts to collect debt not owed", "Debt is not yours")
    assert patterns.case(con, missing) is None


def test_no_paired_case_names_a_company():
    with (ROOT / "transform" / "seeds" / "enforcement_company_matches.csv").open() as f:
        names = [r["company_name"] for r in csv.DictReader(f)]
    assert {t: n for _, t in patterns.CASES.values() if (n := patterns.named(t, names))} == {}


@pytest.mark.parametrize(
    ("text", "company"),
    [
        ("Ada called Rex Servicing about it.", "Rex Servicing Holdings, Inc."),
        ("The letter came from Discover Bank.", "DISCOVER BANK"),
        ("Rex sent the money with Zelle.", "Zelle"),
        ("Rex asked to discover why, and to upgrade the account.", None),
        ("Ada waited one month. One letter came.", None),
        (GOOD, None),
    ],
)
def test_an_example_never_names_a_company(
    con: duckdb.DuckDBPyConnection, text: str, company: str | None
):
    assert patterns.named(text, patterns.company_names(con)) == company


def test_an_example_may_not_say_how_common_it_is_or_run_long():
    assert patterns.faults(GOOD, []) == []
    assert patterns.faults("Many people get such letters.", [])
    assert patterns.faults("It happened to 4% of them.", [])
    assert patterns.faults("word " * 71, [])
    assert patterns.faults(" ", [])


def test_only_approved_examples_are_published(con: duckdb.DuckDBPyConnection, tmp_path: Path):
    replies = {"n": 0}

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "fake-model"}]})
        replies["n"] += 1
        # the first answer names a company, so it is written again
        text = "Ada called Rex Servicing." if replies["n"] == 1 else GOOD
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})

    def draft() -> dict[str, int]:
        with httpx.Client(base_url="http://m/v1", transport=httpx.MockTransport(handle)) as client:
            return patterns.draft_examples(con, tmp_path, client, NOW)

    assert draft() == {"kept": 0, "drafted": 25, "rejected": 0}
    assert replies["n"] == 26
    assert draft()["kept"] == 25

    def shown() -> list[str]:
        data = patterns.build(con, tmp_path)
        rows = [*data["other"]["patterns"], *data["credit_reporting"]["patterns"]]
        return [p["example"]["text"] for p in rows if p["example"]]

    assert shown() == []  # drafted, not approved
    first, second, third, *_ = desk.waiting(tmp_path)
    for d in (first, second, third):
        seen = desk.sha(d["title"], d["text"])
        if d is first:
            desk.decide(tmp_path, d["id"], seen, desk.APPROVED, NOW)
        elif d is second:
            desk.decide(tmp_path, d["id"], seen, desk.SENT_BACK, NOW, reason="Dull")
        else:  # a person's own edit that names a company stays off the site
            named = {"title": d["title"], "text": "Ada called Discover Bank.", "reason": "x"}
            desk.decide(tmp_path, d["id"], seen, desk.CHANGED, NOW, **named)
    assert shown() == [GOOD]
    # the model repeats the text that was sent back, so nothing new waits
    assert draft() == {"kept": 24, "drafted": 0, "rejected": 1}
