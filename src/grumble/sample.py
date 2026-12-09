"""Run the real pipeline on small CSV files: used by the end-to-end test and the site's sample data.

Nothing here touches the real lake: every function works inside the folders it is given.
"""

import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

from grumble.ingest import bronze

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures"
TODAY = FIXTURES / "complaints_sample.csv"
EARLIER = FIXTURES / "complaints_sample_earlier.csv"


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
