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


# A new copy with this share fewer complaints than the last one is refused. Between copies the count
# has only grown; the most removed so far was 90,028 of 12.3 million (0.7%, Dec 2025 to Aug 2026),
# while far more were added. A bigger drop looks like a cut-off or partial file (#48).
MAX_DROP_SHARE = 0.01


class ShrunkCopy(RuntimeError):
    """The newest copy has far fewer complaints than the last one, so it was not landed."""


# Columns never stored. Copies of the file from before 2026 carry consumers' own written accounts;
# the CFPB withdrew them, so Grumble drops them on load rather than keep personal stories.
DROPPED_COLUMNS = {"consumer_complaint_narrative"}


def previous_rows(bronze_dir: Path, snapshot_date: str) -> int | None:
    """Rows in the newest bronze copy before snapshot_date, or None if this copy isn't the newest
    (a backfilled older copy is expected to be smaller) or there is no earlier one."""
    loaded = sorted(bronze_dir.glob("complaints/snapshot_date=*/complaints.parquet"))
    dates = [p.parent.name.removeprefix("snapshot_date=") for p in loaded]
    earlier = [p for p, d in zip(loaded, dates, strict=True) if d < snapshot_date]
    if not earlier or any(d > snapshot_date for d in dates):
        return None
    with duckdb.connect() as con:  # its own connection: the shared default one is not ours
        row = con.execute(
            "SELECT sum(num_rows) FROM parquet_file_metadata(?)", [str(earlier[-1])]
        ).fetchone()
    return int(row[0]) if row and row[0] is not None else None


def load_snapshot(
    snapshot_dir: Path, bronze_dir: Path, max_drop_share: float = MAX_DROP_SHARE
) -> BronzeResult:
    """Convert raw/bulk/<date>/complaints.csv.zip to bronze/complaints/snapshot_date=<date>/.

    Refuses (ShrunkCopy) a newest copy with more than max_drop_share fewer rows than the last."""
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
        counted = con.execute("SELECT count(*) FROM read_parquet(?)", [str(part_path)]).fetchone()
        con.close()
        rows = counted[0] if counted else 0
        previous = previous_rows(bronze_dir, manifest["snapshot_date"])
        if previous and rows < previous * (1 - max_drop_share):
            part_path.unlink()
            out_dir.rmdir()
            raise ShrunkCopy(
                f"copy of {manifest['snapshot_date']} has {rows:,} complaints, the last copy had"
                f" {previous:,}: more than {max_drop_share:.0%} fewer, so it was not landed"
                " (see docs/operations.md, 'When the row-count check fails')"
            )
        part_path.rename(out_path)

    return BronzeResult(path=out_path, rows=rows, new_columns=new_columns)
