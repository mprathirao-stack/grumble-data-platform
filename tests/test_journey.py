"""The raw-to-finished page (src/grumble/journey.py): every field and column is explained."""

import re
from pathlib import Path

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
