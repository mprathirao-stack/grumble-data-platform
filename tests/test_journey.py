"""The raw-to-finished page (src/grumble/journey.py): every field and column is explained."""

import re
from pathlib import Path

import duckdb

from grumble import journey
from grumble.ingest import bronze

STAGING = Path(__file__).parents[1] / "transform" / "models" / "staging" / "stg_complaints.sql"


def test_the_fields_are_the_files_columns_in_order():
    assert [bronze.snake_case(name) for name, _, _ in journey.FIELDS] == list(
        bronze.EXPECTED_COLUMNS
    )


def test_every_cleaned_column_is_shown_once():
    final = STAGING.read_text().rsplit("\nselect\n", 1)[1]
    final = re.sub(r"--.*", "", final)
    cleaned = set(re.findall(r"\bas (\w+)\s*(?:,|\nfrom)", final))
    cleaned |= set(re.findall(r"^    (\w+),$", final, flags=re.MULTILINE))
    shown = [column for _, columns, _ in journey.FIELDS for column in columns]
    assert len(shown) == len(set(shown))
    assert set(shown) == cleaned - {"snapshot_date"}


def test_a_line_is_written_as_the_cfpb_writes_it():
    values = ["2026-12-01", None, "ADA LENDING, LLC", 'Said "no"', "72"]
    assert journey.csv_line(values) == '2026-12-01,,"ADA LENDING, LLC","Said ""no""",72'


def test_matching_shows_one_telling_pair_of_each_decision():
    con = duckdb.connect()
    con.execute("create schema silver; create schema gold; create schema reference")
    con.execute("create table silver.stg_enforcement_actions as select 'a' as action_id")
    con.execute(
        "create table gold.fct_enforcement_actions as"
        " select 'a' as action_id, 'Ada and Rex' as action_title, date '2026-01-01' as filed_on"
    )
    con.execute(
        """
        create table reference.enforcement_company_matches as
        select 'a' as action_id, * from (values
            ('Ada Bank, N.A.', 'ADA BANK, NATIONAL ASSOCIATION', 'exact', 'accept', null),
            ('Rex Loans, Inc.', 'Rex Loans, Inc.', 'exact', 'accept', null),
            ('Rex Student Services', 'REX', 'candidate', 'accept', 'the parent'),
            ('Rex Loans, Inc.', 'Rexx Loans, Inc.', 'candidate', 'reject', 'another company'),
            ('Ada Bank, N.A.', 'Iota Bank', 'candidate', 'reject', 'another company')
        ) t(party, company_name, method, decision, note)
        """
    )
    shown = journey.matching(con)
    assert shown is not None
    assert [(p["outcome"], p["company"]) for p in shown["pairs"]] == [
        ("same", "ADA BANK, NATIONAL ASSOCIATION"),
        ("accepted", "REX"),
        ("rejected", "Rexx Loans, Inc."),
    ]
    assert (shown["same"], shown["accepted"], shown["rejected"], shown["linked"]) == (2, 1, 2, 1)
