"""Bronze keeps values as published, adds load metadata and notices upstream schema changes."""

import json
import zipfile
from pathlib import Path

import duckdb
import pytest

from grumble.ingest import bronze

FIXTURE = Path(__file__).parent / "fixtures" / "complaints_sample.csv"


def make_snapshot(tmp_path: Path, csv_text: str) -> Path:
    snapshot = tmp_path / "raw" / "2026-12-09"
    snapshot.mkdir(parents=True)
    with zipfile.ZipFile(snapshot / "complaints.csv.zip", "w") as zf:
        zf.writestr("complaints.csv", csv_text)
    manifest = {"snapshot_date": "2026-12-09", "sha256": "f" * 64}
    (snapshot / "manifest.json").write_text(json.dumps(manifest))
    return snapshot


def test_snake_case_matches_the_cfpb_headers():
    assert bronze.snake_case("Timely response?") == "timely_response"
    assert bronze.snake_case("Sub-product") == "sub_product"
    assert bronze.snake_case("Company response to consumer") == "company_response_to_consumer"


def test_load_keeps_rows_as_text_and_adds_load_columns(tmp_path):
    snapshot = make_snapshot(tmp_path, FIXTURE.read_text())
    (tmp_path / "bronze").mkdir()
    result = bronze.load_snapshot(snapshot, tmp_path / "bronze")

    assert result.rows == 4
    assert result.new_columns == []
    assert result.path.parent.name == "snapshot_date=2026-12-09"
    con = duckdb.connect()
    zip_codes = con.execute(
        "SELECT zip_code FROM read_parquet(?) ORDER BY complaint_id", [str(result.path)]
    ).fetchall()
    assert zip_codes[0] == ("02134",)  # leading zero kept: everything stays text
    meta = con.execute(
        "SELECT DISTINCT _snapshot_date::VARCHAR, _source_sha256 FROM read_parquet(?)",
        [str(result.path)],
    ).fetchall()
    assert meta == [("2026-12-09", "f" * 64)]


def test_a_missing_column_stops_the_load(tmp_path):
    lines = FIXTURE.read_text().splitlines()
    header = lines[0].replace(",Tags", "")
    rows = [line.split(",") for line in lines[1:]]
    tag_index = lines[0].split(",").index("Tags")
    body = "\n".join(",".join(r[:tag_index] + r[tag_index + 1 :]) for r in rows)
    snapshot = make_snapshot(tmp_path, header + "\n" + body + "\n")
    (tmp_path / "bronze").mkdir()
    with pytest.raises(ValueError, match="tags"):
        bronze.load_snapshot(snapshot, tmp_path / "bronze")


def test_a_new_upstream_column_is_kept_and_reported():
    assert bronze.check_columns([*_headers(), "Brand new field"]) == ["brand_new_field"]


def _headers() -> list[str]:
    return FIXTURE.read_text().splitlines()[0].split(",")


def test_older_files_load_without_consumer_narratives(tmp_path):
    # Copies of the file from before 2026 have 18 columns, including consumers' written accounts.
    earlier = (Path(__file__).parent / "fixtures" / "complaints_sample_earlier.csv").read_text()
    result = bronze.load_snapshot(make_snapshot(tmp_path, earlier), tmp_path / "bronze")
    columns = duckdb.read_parquet(str(result.path)).columns
    assert "consumer_complaint_narrative" not in columns
    assert {"consumer_consent_provided", "consumer_disputed"} <= set(columns)
    assert result.rows == 4
