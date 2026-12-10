"""Matching enforcement-action parties to complaint companies."""

from pathlib import Path

import pytest

from grumble import match


@pytest.mark.parametrize(
    ("title", "parties"),
    [
        ("Wise US Inc.", ["Wise US Inc."]),
        (
            "TransUnion Rental Screening Solutions, Inc. and Trans Union LLC",
            ["TransUnion Rental Screening Solutions, Inc.", "Trans Union LLC"],
        ),
        ("Flurish, Inc., d/b/a LendUp", ["Flurish, Inc.", "LendUp"]),
        (
            "Pension Funding, LLC; Pension Income, LLC; Steven Covey; and Rex Hofelter",
            ["Pension Funding, LLC", "Pension Income, LLC", "Steven Covey", "Rex Hofelter"],
        ),
        (
            "Citibank, N.A., Department Stores National Bank, and CitiFinancial Servicing, LLC",
            ["Citibank, N.A.", "Department Stores National Bank", "CitiFinancial Servicing, LLC"],
        ),
        (
            "NDG Financial Corp., Northway Broker, Ltd. Et al.",
            ["NDG Financial Corp.", "Northway Broker, Ltd."],
        ),
        ("Wells Fargo Bank, N.A. (2022)", ["Wells Fargo Bank, N.A."]),
    ],
)
def test_parties_splits_a_title_into_the_companies_and_people_named(
    title: str, parties: list[str]
) -> None:
    assert match.parties(title) == parties


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("Wells Fargo Bank, N.A.", "wells fargo bank"),
        ("WELLS FARGO & COMPANY", "wells fargo"),
        ("BANK OF AMERICA, NATIONAL ASSOCIATION", "bank of america"),
        ("Experian Information Solutions Inc.", "experian information solutions"),
        ("Ocwen Financial Corporation", "ocwen financial"),
        ("The Bancorp Bank", "bancorp bank"),
        ("Weltman, Weinberg & Reis Co., L.P.A.", "weltman weinberg reis"),
        ("Draper and Kramer Mortgage Corp.", "draper kramer mortgage"),
        ("Draper & Kramer Mortgage Corporation", "draper kramer mortgage"),
    ],
)
def test_key_drops_case_punctuation_and_legal_suffixes(name: str, key: str) -> None:
    assert match.key(name) == key


def test_a_person_is_recognised_and_never_matched() -> None:
    assert match.looks_like_person("Steven Covey")
    assert match.looks_like_person("Thomas G. Macey")
    assert not match.looks_like_person("Trans Union LLC")
    assert not match.looks_like_person("Wise US Inc.")
    assert not match.looks_like_person("Atlantic Union Bank")
    proposals = match.propose({"a": "Steven Covey"}, ["STEVEN COVEY"])
    assert proposals == []


def test_propose_accepts_exact_keys_and_lists_close_ones_for_review() -> None:
    actions = {
        "ocwen": "Ocwen Financial Corporation and Ocwen Loan Servicing, LLC",
        "transunion": "TransUnion Rental Screening Solutions, Inc. and Trans Union LLC",
        "nobody": "Tiny Collections, LLC",
    }
    companies = [
        "OCWEN LOAN SERVICING LLC",
        "Ocwen Financial Corporation",
        "TRANSUNION INTERMEDIATE HOLDINGS, INC.",
        "Big Bank, N.A.",
    ]
    got = {(p.action_id, p.party, p.company, p.method) for p in match.propose(actions, companies)}
    assert ("ocwen", "Ocwen Financial Corporation", "Ocwen Financial Corporation", "exact") in got
    assert ("ocwen", "Ocwen Loan Servicing, LLC", "OCWEN LOAN SERVICING LLC", "exact") in got
    # close but not the same company name: listed for a person to decide, never accepted
    assert any(
        p[0] == "transunion"
        and p[2] == "TRANSUNION INTERMEDIATE HOLDINGS, INC."
        and p[3] == "candidate"
        for p in got
    )
    assert not any(p[0] == "nobody" for p in got)


def test_update_keeps_decisions_adds_exact_matches_and_leaves_candidates_to_review() -> None:
    reviewed = [
        match.Row(
            "tu",
            "Trans Union LLC",
            "TRANSUNION INTERMEDIATE HOLDINGS, INC.",
            "candidate",
            "accept",
            "the parent company the complaints name",
        ),
        match.Row(
            "cm",
            "CitiMortgage, Inc.",
            "Citizen Mortgage LLC",
            "candidate",
            "reject",
            "a different company",
        ),
    ]
    proposals = [
        match.Proposal(
            "tu", "Trans Union LLC", "TRANSUNION INTERMEDIATE HOLDINGS, INC.", "candidate", 0.6
        ),
        match.Proposal("cm", "CitiMortgage, Inc.", "Citizen Mortgage LLC", "candidate", 0.89),
        match.Proposal("af", "Afni, Inc.", "AFNI INC.", "exact", 1.0),
        match.Proposal("cc", "CareCredit LLC", "Car Credit Inc", "candidate", 0.86),
    ]
    rows = match.update(reviewed, proposals)
    by = {(r.action_id, r.company_name): r for r in rows}
    assert by[("tu", "TRANSUNION INTERMEDIATE HOLDINGS, INC.")].decision == "accept"
    assert by[("cm", "Citizen Mortgage LLC")].decision == "reject"  # a "no" stays a no
    assert by[("af", "AFNI INC.")].decision == "accept"  # exact matches are accepted
    assert by[("cc", "Car Credit Inc")].decision == ""  # new candidates wait for a person
    assert len(rows) == 4


def test_the_table_round_trips_and_a_bad_decision_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "matches.csv"
    rows = [match.Row("a", "A, Inc.", "A INC", "exact", "accept", match.SAME_NAME)]
    match.write_rows(path, rows)
    assert match.read_rows(path) == rows
    path.write_text(path.read_text().replace(",accept,", ",maybe,"))
    with pytest.raises(ValueError, match="line 2: decision must be"):
        match.read_rows(path)
