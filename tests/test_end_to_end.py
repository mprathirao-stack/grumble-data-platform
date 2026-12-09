"""The whole pipeline on the synthetic fixture: bronze → dbt build (all tests) → publish → contract.

This runs in CI on every push, so a change to any layer is checked against every other layer,
including the site's data contract (contracts/site.schema.json, made from the site's zod schema).
"""

import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import duckdb
import jsonschema
import pytest

from grumble import publish
from grumble.ingest import bronze

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "complaints_sample.csv"
EARLIER = ROOT / "tests" / "fixtures" / "complaints_sample_earlier.csv"
SCHEMA = json.loads((ROOT / "contracts" / "site.schema.json").read_text())


def land(data: Path, csv: Path, day: str) -> None:
    """Put a fixture CSV in the lake as the raw snapshot for `day`, then load it into bronze."""
    raw = data / "raw" / "bulk" / day
    raw.mkdir(parents=True)
    with zipfile.ZipFile(raw / "complaints.csv.zip", "w") as zf:
        zf.write(csv, "complaints.csv")
    manifest = {
        "url": "https://example.test/complaints.csv.zip",
        "last_modified": "Wed, 09 Dec 2026 10:14:52 GMT",
        "etag": None,
        "snapshot_date": day,
        "bytes": 1234,
        "sha256": "0" * 64,
        "downloaded_at": "2026-12-09T12:00:00+00:00",
    }
    (raw / "manifest.json").write_text(json.dumps(manifest))
    (data / "bronze").mkdir(exist_ok=True)
    bronze.load_snapshot(raw, data / "bronze")


def dbt_build(data: Path, target: Path, logs: Path) -> None:
    """dbt runs in its own process, as in production, so its DuckDB connection is closed before
    publish opens the warehouse read-only."""
    dbt = Path(sys.executable).parent / "dbt"
    result = subprocess.run(
        [
            str(dbt), "build",
            "--project-dir", str(ROOT / "transform"),
            "--profiles-dir", str(ROOT / "transform"),
            "--target-path", str(target),
            "--log-path", str(logs),
        ],
        env={**os.environ, "CFPB_DATA_DIR": str(data)},
        capture_output=True,
        text=True,
        check=False,
    )  # fmt: skip
    assert result.returncode == 0, result.stdout[-2000:]


@pytest.fixture
def built(tmp_path: Path) -> tuple[Path, Path]:
    """Today's snapshot, a full dbt build, then an older snapshot backfilled and built again.

    The second build is incremental, so this also checks that a backfilled *older* snapshot is
    picked up (the versions model adds snapshots it hasn't stored, not just newer ones).
    """
    data, target = tmp_path / "data", tmp_path / "dbt-target"
    land(data, FIXTURE, "2026-12-09")
    dbt_build(data, target, tmp_path / "logs")
    land(data, EARLIER, "2026-11-25")
    dbt_build(data, target, tmp_path / "logs")
    return data, target


def test_dbt_build_passes_and_site_data_meets_the_contract(
    built: tuple[Path, Path], tmp_path: Path
):
    data, target = built
    out = tmp_path / "site"
    publish.publish(data / "warehouse.duckdb", target, data / "raw" / "bulk", out)
    site = json.loads((out / "site.json").read_text())

    jsonschema.validate(site, SCHEMA)
    assert site["summary"]["complaints"] == 4
    assert site["pipeline"]["tests"] == site["pipeline"]["tests_passed"] > 0
    assert sum(m["credit_bureaus"] + m["other_companies"] for m in site["monthly"]) == 4
    history = site["history"]
    assert [s["snapshot_date"] for s in history["snapshots"]] == ["2026-11-25", "2026-12-09"]
    assert history["changes"][0]["removed"] == 1
    assert history["transitions"][0]["to_response"] == "Closed with explanation"


def test_history_records_every_kind_of_change(built: tuple[Path, Path]):
    data, _ = built
    with duckdb.connect(str(data / "warehouse.duckdb"), read_only=True) as con:
        changes = con.sql(
            "select from_snapshot::varchar, to_snapshot::varchar, complaints, added, removed,"
            " changed, response_changed, recategorized, unchanged from gold.agg_snapshot_changes"
        ).fetchall()
        transitions = con.sql(
            "select from_response, to_response, complaints from gold.agg_response_transitions"
        ).fetchall()
        history = con.sql(
            "select complaint_id, version, valid_from::varchar, valid_to::varchar,"
            " company_response, is_removed from gold.dim_complaint_history"
            " order by complaint_id, version"
        ).fetchall()

    # 1001 is new, 1005 was removed, 1002 was closed, 1003 was recategorized, 1004 stayed the same.
    assert changes == [("2026-11-25", "2026-12-09", 4, 1, 1, 2, 1, 1, 1)]
    assert transitions == [("In progress", "Closed with explanation", 1)]
    assert history == [
        (1001, 1, "2026-12-09", None, "In progress", False),
        (1002, 1, "2026-11-25", "2026-12-09", "In progress", False),
        (1002, 2, "2026-12-09", None, "Closed with explanation", False),
        (1003, 1, "2026-11-25", "2026-12-09", "Closed with non-monetary relief", False),
        (1003, 2, "2026-12-09", None, "Closed with non-monetary relief", False),
        (1004, 1, "2026-11-25", None, "Closed with monetary relief", False),
        (1005, 1, "2026-11-25", None, "Closed with explanation", True),
    ]
