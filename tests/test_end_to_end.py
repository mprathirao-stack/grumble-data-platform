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

import jsonschema
import pytest

from grumble import publish
from grumble.ingest import bronze

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "complaints_sample.csv"
SCHEMA = json.loads((ROOT / "contracts" / "site.schema.json").read_text())


@pytest.fixture
def built(tmp_path: Path) -> tuple[Path, Path]:
    """Run bronze and a full dbt build against the fixture in a throwaway data folder."""
    data = tmp_path / "data"
    raw = data / "raw" / "bulk" / "2026-12-09"
    raw.mkdir(parents=True)
    with zipfile.ZipFile(raw / "complaints.csv.zip", "w") as zf:
        zf.write(FIXTURE, "complaints.csv")
    manifest = {
        "url": "https://example.test/complaints.csv.zip",
        "last_modified": "Wed, 09 Dec 2026 10:14:52 GMT",
        "etag": None,
        "snapshot_date": "2026-12-09",
        "bytes": 1234,
        "sha256": "0" * 64,
        "downloaded_at": "2026-12-09T12:00:00+00:00",
    }
    (raw / "manifest.json").write_text(json.dumps(manifest))
    (data / "bronze").mkdir()
    bronze.load_snapshot(raw, data / "bronze")

    # dbt runs in its own process, as in production, so its DuckDB connection is closed before
    # publish opens the warehouse read-only.
    target = tmp_path / "dbt-target"
    dbt = Path(sys.executable).parent / "dbt"
    result = subprocess.run(
        [
            str(dbt), "build",
            "--project-dir", str(ROOT / "transform"),
            "--profiles-dir", str(ROOT / "transform"),
            "--target-path", str(target),
            "--log-path", str(tmp_path / "dbt-logs"),
        ],
        env={**os.environ, "CFPB_DATA_DIR": str(data)},
        capture_output=True,
        text=True,
        check=False,
    )  # fmt: skip
    assert result.returncode == 0, result.stdout[-2000:]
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
