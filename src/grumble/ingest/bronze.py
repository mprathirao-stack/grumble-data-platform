"""Land a raw bulk snapshot in the bronze layer as Parquet.

Bronze keeps every value as text, exactly as published, so nothing is lost if our typing rules turn
out to be wrong; typing and cleaning happen later in dbt (silver). Column names are converted to
snake_case, and three load columns are added: _snapshot_date, _source_sha256 and _loaded_at.
"""

import json
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import duckdb

# The 15 columns the CFPB publishes as of Dec 2026. Missing ones stop the load; new ones are kept
# and reported, so a change upstream is visible instead of silently dropped.
EXPECTED_COLUMNS = [
    "date_received",
    "product",
    "sub_product",
    "issue",
    "sub_issue",
    "company_public_response",
    "company",
    "state",
    "zip_code",
    "tags",
    "submitted_via",
    "date_sent_to_company",
    "company_response_to_consumer",
    "timely_response",
    "complaint_id",
]


def snake_case(header: str) -> str:
    """'Timely response?' -> 'timely_response', 'Sub-product' -> 'sub_product'."""
    return re.sub(r"[^a-z0-9]+", "_", header.strip().lower()).strip("_")


@dataclass(frozen=True)
class BronzeResult:
    path: Path
    rows: int
    new_columns: list[str]


def check_columns(headers: list[str]) -> list[str]:
    """Raise if an expected column is missing; return any columns we did not expect."""
    names = [snake_case(h) for h in headers]
    missing = [c for c in EXPECTED_COLUMNS if c not in names]
    if missing:
        raise ValueError(f"bulk file is missing expected columns: {missing}")
    return [n for n in names if n not in EXPECTED_COLUMNS]


# Columns never stored. Copies of the file from before 2026 carry consumers' own written accounts;
# the CFPB withdrew them, so Grumble drops them on load rather than keep personal stories.
DROPPED_COLUMNS = {"consumer_complaint_narrative"}


def load_snapshot(snapshot_dir: Path, bronze_dir: Path) -> BronzeResult:
    """Convert raw/bulk/<date>/complaints.csv.zip to bronze/complaints/snapshot_date=<date>/."""
    manifest = json.loads((snapshot_dir / "manifest.json").read_text())
    out_dir = bronze_dir / "complaints" / f"snapshot_date={manifest['snapshot_date']}"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "complaints.parquet"

    with tempfile.TemporaryDirectory(dir=bronze_dir) as tmp:
        with zipfile.ZipFile(snapshot_dir / "complaints.csv.zip") as zf:
            [member] = [n for n in zf.namelist() if n.endswith(".csv")]
            csv_path = Path(tmp) / "complaints.csv"
            with zf.open(member) as src, csv_path.open("wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)

        con = duckdb.connect()
        headers = [
            row[0]
            for row in con.execute(
                "SELECT column_name FROM (DESCRIBE SELECT * FROM read_csv(?, all_varchar = true))",
                [str(csv_path)],
            ).fetchall()
        ]
        new_columns = check_columns(headers)
        select_list = ", ".join(
            f'"{h}" AS {snake_case(h)}' for h in headers if snake_case(h) not in DROPPED_COLUMNS
        )
        loaded_at = datetime.now(UTC).isoformat(timespec="seconds")
        # Write beside the target and rename when complete, so a failed load never leaves a
        # file that looks finished.
        part_path = out_dir / "complaints.parquet.part"

        def copy(parallel: bool) -> None:
            con.execute(
                f"""
                COPY (
                    SELECT {select_list},
                           DATE '{manifest["snapshot_date"]}' AS _snapshot_date,
                           '{manifest["sha256"]}' AS _source_sha256,
                           TIMESTAMPTZ '{loaded_at}' AS _loaded_at
                    FROM read_csv(?, all_varchar = true, parallel = {str(parallel).lower()})
                ) TO '{part_path}' (FORMAT parquet, COMPRESSION zstd)
                """,
                [str(csv_path)],
            )

        try:
            copy(parallel=True)
        except duckdb.NotImplementedException:
            # Older files have multi-line quoted narratives, which the parallel reader can't
            # split safely; DuckDB says so rather than guessing, and one thread reads them fine.
            copy(parallel=False)
        part_path.rename(out_path)
        rows = con.execute("SELECT count(*) FROM read_parquet(?)", [str(out_path)]).fetchone()
        con.close()

    return BronzeResult(path=out_path, rows=rows[0] if rows else 0, new_columns=new_columns)
