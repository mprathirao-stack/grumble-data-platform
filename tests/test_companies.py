"""Company pages (#53): which complaint names make one company, and the page records."""

from datetime import date

import duckdb

from grumble import companies


def test_names_matched_to_the_same_party_are_one_company():
    got = companies.group(
        [
            ("a1", "Flagstar Bank, N.A.", "k1", "Flagstar Bank, N.A."),
            ("a1", "Flagstar Bank, N.A.", "k2", "Flagstar Bank, National Association"),
            ("a2", "FLAGSTAR BANK NA", "k1", "Flagstar Bank, N.A."),
        ]
    )
    assert len(got) == 1
    assert got[0].keys == {"k1", "k2"}
    assert got[0].actions == {"a1", "a2"}


def test_co_defendants_in_one_action_stay_separate():
    got = companies.group(
        [
            ("a1", "Ada Lending, LLC", "k1", "ADA LENDING"),
            ("a1", "Rex Servicing Inc.", "k2", "REX SERVICING"),
        ]
    )
    assert sorted(sorted(c.keys) for c in got) == [["k1"], ["k2"]]
    assert all(c.actions == {"a1"} for c in got)


def test_a_name_links_two_party_spellings():
    # one complaint name matched to two spellings of a party joins them into one company
    got = companies.group(
        [
            ("a1", "Ada Lending LLC", "k1", "ADA LENDING"),
            ("a2", "Ada Lending Holdings", "k1", "ADA LENDING"),
            ("a2", "Ada Lending Holdings", "k2", "ADA LENDING HOLDINGS"),
        ]
    )
    assert len(got) == 1 and got[0].keys == {"k1", "k2"}


def test_slugify():
    assert companies.slugify("U.S. BANCORP") == "u-s-bancorp"
    assert companies.slugify("!!!") == "company"


def warehouse() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("create schema gold; create schema reference")
    con.execute(
        """
        create table reference.enforcement_company_matches as select * from (values
            ('a1', 'Ada Lending, LLC', 'ADA LENDING LLC', 'accept'),
            ('a1', 'Ada Lending, LLC', 'Ada Lending', 'accept'),
            ('a1', 'Ada Lending, LLC', 'ADA LENDING TYPO', 'reject')
        ) t(action_id, party, company_name, decision)
        """
    )
    con.execute(
        """
        create table gold.bridge_enforcement_companies as select * from (values
            ('a1', 'k1', 'ADA LENDING LLC'),
            ('a1', 'k2', 'Ada Lending')
        ) t(action_id, company_key, company_name)
        """
    )
    con.execute(
        """
        create table gold.agg_company_month as select * from (values
            (date '2024-01-01', 'k1', 30, 30, 27),
            (date '2024-01-01', 'k2', 10, 0, 0),
            (date '2024-01-01', 'other', 960, 900, 880),
            (date '2024-02-01', 'k1', 5, 5, 5),
            (date '2024-02-01', 'other', 95, 90, 90)
        ) t(month_start, company_key, complaints, with_response, timely)
        """
    )
    con.execute(
        """
        create table gold.fct_enforcement_actions as select * from (values
            ('a1', 'Ada Lending, LLC', date '2024-01-20', 'https://example.com/a1', 1000, null,
             true, 'Expired/Terminated/Dismissed')
        ) t(action_id, action_title, filed_on, url, civil_penalty_usd, redress_usd, is_closed,
            status)
        """
    )
    return con


def test_build_sums_names_and_leaves_out_the_newest_month():
    listing, pages = companies.build(warehouse())
    assert [c["slug"] for c in listing] == ["ada-lending-llc"]
    page = pages["ada-lending-llc"]
    assert page["name"] == "ADA LENDING LLC"  # the name with the most complaints
    assert page["other_names"] == ["Ada Lending"]
    # February is the newest month in the warehouse, still arriving, so it is left out
    assert page["months"] == [
        {"month": date(2024, 1, 1).isoformat(), "complaints": 40, "share": 0.04, "timely": 0.9}
    ]
    assert page["complaints"] == 40
    assert page["actions"][0]["filed_on"] == "2024-01-20"
    assert page["actions"][0]["closed"] is True
    assert page["actions"][0]["several_parties"] is False
    assert listing[0]["last_action"] == "2024-01-20"


def test_build_with_no_complaints_is_empty():
    con = warehouse()
    con.execute("delete from gold.agg_company_month")
    assert companies.build(con) == ([], {})


def test_an_action_naming_several_parties_is_marked():
    assert companies.several_parties("Ada Lending, LLC and Rex Servicing, Inc.")
    assert companies.several_parties("Ada Lending, LLC, et al.")
    assert not companies.several_parties("Ada Lending, LLC")
