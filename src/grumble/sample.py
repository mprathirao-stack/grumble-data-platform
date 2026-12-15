"""Run the real pipeline on small CSV files: used by the end-to-end test and the site's sample data.

Nothing here touches the real lake: every function works inside the folders it is given.
"""

import csv
import json
import os
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

from grumble import lake, lakehouse
from grumble.ingest import api, bronze

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures"
TODAY = FIXTURES / "complaints_sample.csv"
EARLIER = FIXTURES / "complaints_sample_earlier.csv"


def land(data: Path, csv: Path, day: str, max_drop_share: float = bronze.MAX_DROP_SHARE) -> None:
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
    bronze.load_snapshot(raw, data / "bronze", max_drop_share)
    lake.register(data)


def dbt_build(
    data: Path, target: Path, logs: Path, dbt_vars: str | None = None, *, expect_ok: bool = True
) -> str:
    """dbt runs in its own process, as in production, so its DuckDB connection is closed before
    publish opens the warehouse read-only. Returns dbt's output; a test that expects a failing
    build passes expect_ok=False."""
    dbt = Path(sys.executable).parent / "dbt"
    result = subprocess.run(
        [
            str(dbt), "build",
            "--project-dir", str(ROOT / "transform"),
            "--profiles-dir", str(ROOT / "transform"),
            "--target-path", str(target),
            "--log-path", str(logs),
            *(["--vars", dbt_vars] if dbt_vars else []),
        ],
        env={**os.environ, **lakehouse.dbt_env(), "CFPB_DATA_DIR": str(data)},
        capture_output=True,
        text=True,
        check=False,
    )  # fmt: skip
    assert (result.returncode == 0) == expect_ok, result.stdout[-2000:]
    return result.stdout


def api_hit(row: dict[str, str], received_at: str, response: str | None = None) -> dict[str, Any]:
    """A bulk-file CSV row as the search API returns it (field names differ; times are UTC)."""
    stamp = datetime.fromisoformat(received_at)
    return {
        "_source": {
            "complaint_id": row["Complaint ID"],
            "date_received": received_at.replace("+00:00", ".000Z"),
            "date_sent_to_company": received_at.replace("+00:00", ".000Z"),
            "product": row["Product"],
            "sub_product": row["Sub-product"] or None,
            "issue": row["Issue"],
            "sub_issue": row["Sub-issue"] or None,
            "company": row["Company"],
            "company_response": response or row["Company response to consumer"],
            "company_public_response": row["Company public response"] or None,
            "state": row["State"] or None,
            "zip_code": row["ZIP code"] or None,
            "tags": row["Tags"] or None,
            "submitted_via": row["Submitted via"],
            "timely": row["Timely response?"],
        },
        "sort": [int(stamp.timestamp() * 1000), row["Complaint ID"]],
    }


def fixture_api_hits(csv_path: Path) -> list[dict[str, Any]]:
    """The fixture's complaints as the API would show them, with three deliberate wrinkles:
    1001 arrives at 03:30 UTC (the evening before in US Eastern time), 1002's company has
    responded since the bulk file, and 1099 arrived after the bulk file was published."""
    with csv_path.open(newline="") as f:
        rows = {r["Complaint ID"]: r for r in csv.DictReader(f)}
    hits = [
        api_hit(rows["1001"], "2026-12-01T03:30:00+00:00"),
        api_hit(rows["1002"], "2026-11-20T15:00:00+00:00", response="Closed with monetary relief"),
        api_hit(rows["1003"], "2026-11-15T18:45:00+00:00"),
    ]
    late = {**rows["1001"], "Complaint ID": "1099", "Date received": "2026-12-09"}
    return [*hits, api_hit(late, "2026-12-09T14:00:00+00:00")]


def pull_api(data: Path, hits: list[dict[str, Any]], today: datetime) -> None:
    """Run the real dlt pull against a fake API that serves `hits` (one page)."""

    def serve(request: httpx.Request) -> httpx.Response:
        since = request.url.params["date_received_min"]
        page = [h for h in hits if h["_source"]["date_received"][:10] >= since]
        meta = {"last_updated": today.isoformat(), "is_data_stale": False, "has_data_issue": False}
        return httpx.Response(200, json={"hits": {"hits": page}, "_meta": meta})

    client = httpx.Client(base_url="https://api.test/", transport=httpx.MockTransport(serve))
    api.run(data / "warehouse.duckdb", data / "dlt", client=client, today=today, pause=0)
