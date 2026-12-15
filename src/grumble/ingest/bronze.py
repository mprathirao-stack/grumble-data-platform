"""Land a raw bulk snapshot in the bronze layer as Parquet.

Bronze keeps every value as text, exactly as published, so nothing is lost if our typing rules turn
out to be wrong; typing and cleaning happen later in dbt (silver). Column names are converted to
snake_case, and three load columns are added: _snapshot_date, _source_sha256 and _loaded_at.

**Changes, not full copies (#32).** The first copy is stored in full. Each later copy is stored as
a change file: the complaints that are new or differ in any column from the copy before, plus one
row marked "removed" (only its complaint_id) for each complaint the copy no longer has; the column
_change says which. Any copy can be rebuilt exactly: take the last full copy on or before it and,
from it and every change file after it, the newest row of each complaint, leaving out the removed
ones (`rebuilt_sql`). A change file is kept only after that rebuild matched the downloaded file
in every column; the copy's row count, SHA-256 and column order travel in the change file's own
Parquet metadata. Copies stored in full before this change stay as they are.
"""

import json
import os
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
    # added/changed/removed when stored as changes; None when stored in full
    changes: dict[str, int] | None = None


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


CHANGE_COLUMN = "_change"  # "added", "changed" or "removed"; absent in a full copy
LOAD_COLUMNS = ("_snapshot_date", "_source_sha256", "_loaded_at")
KEY = "complaint_id"
META = "grumble."  # prefix of the facts kept in a change file's Parquet metadata
# bronze's own files, read without a column made from the folder name (snapshot_date=...)
READ = "read_parquet(?, hive_partitioning = false)"
READ_MANY = "read_parquet(?, union_by_name = true, hive_partitioning = false)"


class BackfillRefused(RuntimeError):
    """An older copy can't be added once later copies are stored as changes against each other."""


class DuplicateComplaints(RuntimeError):
    """The copy has the same complaint ID more than once, so it can't be stored as changes."""


class ChangesMismatch(RuntimeError):
    """A change file did not rebuild the copy exactly, so it was not kept."""


@dataclass(frozen=True)
class Copy:
    date: str
    path: Path
    changes: bool  # a change file; otherwise a full copy


def metadata(path: Path) -> dict[str, str]:
    """The grumble.* facts in a bronze file's Parquet metadata (none in a full copy)."""
    with duckdb.connect() as con:
        rows = con.execute(
            "SELECT decode(key), decode(value) FROM parquet_kv_metadata(?)", [str(path)]
        ).fetchall()
    return {k.removeprefix(META): v for k, v in rows if k.startswith(META)}


def copies(bronze_dir: Path) -> list[Copy]:
    """Every stored copy, oldest first (unfinished files end in .part and are not listed)."""
    found = []
    for path in sorted(bronze_dir.glob("complaints/snapshot_date=*/complaints.parquet")):
        date = path.parent.name.removeprefix("snapshot_date=")
        found.append(Copy(date, path, metadata(path).get("kind") == "changes"))
    return found


def copy_rows(path: Path) -> int:
    """Complaints in the copy a bronze file stores, whether in full or as changes."""
    facts = metadata(path)
    if facts.get("kind") == "changes":
        return int(facts["rows"])
    with duckdb.connect() as con:
        [(rows,)] = con.execute(
            "SELECT sum(num_rows) FROM parquet_file_metadata(?)", [str(path)]
        ).fetchall()
    return int(rows or 0)


def data_columns(path: Path) -> list[str]:
    """The copy's own columns in file order, without load or change columns."""
    facts = metadata(path)
    if facts.get("kind") == "changes":
        return json.loads(facts["columns"])
    with duckdb.connect() as con:
        names = [
            r[0]
            for r in con.execute(
                "DESCRIBE SELECT * FROM read_parquet(?, hive_partitioning = false)", [str(path)]
            ).fetchall()
        ]
    return [n for n in names if n not in LOAD_COLUMNS and n != CHANGE_COLUMN]


def chain(stored: list[Copy], date: str) -> list[Copy]:
    """The files that rebuild the copy of `date`: the last full copy on or before it and every
    change file after that, up to `date`."""
    upto = [c for c in stored if c.date <= date]
    if not upto or upto[-1].date != date:
        raise ValueError(f"no stored copy of {date}")
    fulls = [i for i, c in enumerate(upto) if not c.changes]
    if not fulls:
        raise ValueError(f"no full copy on or before {date} to rebuild it from")
    return upto[fulls[-1] :]


def quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def state_sql(files: list[Path], columns: list[str]) -> str:
    """SQL for the complaints as of the last file: the newest row of each complaint across the
    files, removed ones left out, with only `columns` (missing ones as null). The file list is
    the query's one parameter."""
    with duckdb.connect() as con:
        present = {
            r[0]
            for r in con.execute(
                f"DESCRIBE SELECT * FROM {READ_MANY}",
                [[str(f) for f in files]],
            ).fetchall()
        }
    picked = ", ".join(
        quote(c) if c in present else f"NULL::VARCHAR AS {quote(c)}" for c in columns
    )
    change = quote(CHANGE_COLUMN) if CHANGE_COLUMN in present else "NULL::VARCHAR"
    # column names come from the files' own schemas, quoted; the file list is a parameter
    return f"""
        SELECT {picked} FROM (
            SELECT *, {change} AS __change
            FROM {READ_MANY}
            QUALIFY row_number() OVER (PARTITION BY {KEY} ORDER BY _snapshot_date DESC) = 1
        ) WHERE __change IS DISTINCT FROM 'removed'
    """  # nosec: see above


def rebuilt_sql(bronze_dir: Path, date: str) -> tuple[str, list[object]]:
    """SQL and parameters for the copy of `date` exactly as downloaded, rebuilt if it is stored
    as changes: its own columns in its own order, then the load columns."""
    stored = copies(bronze_dir)
    files = chain(stored, date)
    last = files[-1]
    if not last.changes:
        return "SELECT * FROM read_parquet(?, hive_partitioning = false)", [str(last.path)]
    facts = metadata(last.path)
    columns = json.loads(facts["columns"])
    sql = f"""
        SELECT *, DATE '{date}' AS _snapshot_date, ? AS _source_sha256,
               ?::TIMESTAMPTZ AS _loaded_at
        FROM ({state_sql([c.path for c in files], columns)})
    """  # nosec: date is a stored partition's own name; values are parameters
    return sql, [facts["sha256"], facts["loaded_at"], [str(c.path) for c in files]]


def fingerprint(con: duckdb.DuckDBPyConnection, sql: str, params: list[object]) -> list[tuple]:
    """The row count, and per column (by name) a count of values and a sum of their hashes, without
    the load time: equal fingerprints mean the same values in every column (bar a collision)."""
    columns = sorted(
        r[0]
        for r in con.execute(f"DESCRIBE {sql}", params).fetchall()  # nosec: our own SQL
        if r[0] != "_loaded_at"
    )
    parts = ", ".join(f"count({quote(c)}), sum(hash({quote(c)}))" for c in columns)
    return con.execute(f"SELECT count(*), {parts} FROM ({sql})", params).fetchall()  # nosec


def write_copy(bronze_dir: Path, date: str, target: Path) -> None:
    """Write the copy of `date` in full to `target` (rebuilt if it is stored as changes)."""
    sql, params = rebuilt_sql(bronze_dir, date)
    target.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect() as con:
        con.execute(f"COPY ({sql}) TO '{target}' (FORMAT parquet, COMPRESSION zstd)", params)  # nosec: target is our own path


def write_changes(full: Path, previous: list[Copy], out: Path) -> dict[str, int]:
    """Write the changes from the copy `previous` rebuilds to the full copy in `full`, to `out`,
    and check they rebuild it exactly. Returns the counts of each kind of change."""
    columns = data_columns(full)
    with duckdb.connect() as con:
        # the same cap as dbt's (transform/profiles.yml): the machine runs other things too;
        # past it the joins spill to a folder beside bronze, removed afterwards
        spill = out.parent.parent.parent / ".duckdb-spill"
        con.execute(f"SET memory_limit = '{os.environ.get('GRUMBLE_DUCKDB_MEMORY', '16GB')}'")
        con.execute(f"SET temp_directory = '{spill}'")
        [(date, sha, loaded_at)] = con.execute(
            "SELECT _snapshot_date::VARCHAR, _source_sha256, _loaded_at::VARCHAR"
            " FROM read_parquet(?, hive_partitioning = false) LIMIT 1",
            [str(full)],
        ).fetchall()
        rows = copy_rows(full)
        repeated = con.execute(
            f"SELECT {KEY}, count(*) FROM {READ} GROUP BY 1 HAVING count(*) > 1 ORDER BY 2 DESC, 1",
            [str(full)],
        ).fetchall()
        if repeated:
            examples = ", ".join(f"{k} ({n} times)" for k, n in repeated[:3])
            raise DuplicateComplaints(
                f"the copy of {date} has {len(repeated):,} complaint IDs more than once"
                f" (e.g. {examples}); it was not landed"
            )
        new_cols = ", ".join(f"n.{quote(c)}" for c in columns)
        old_cols = ", ".join(f"p.{quote(c)}" for c in columns)
        con.execute(
            f"CREATE TEMP TABLE prev AS {state_sql([c.path for c in previous], columns)}",
            [[str(c.path) for c in previous]],
        )  # nosec: column names from the file's schema, quoted
        part = out.with_name("changes.parquet.part")  # not the full copy's .part name
        facts = {
            "kind": "changes",
            "rows": str(rows),
            "columns": json.dumps(columns),
            "sha256": sha,
            "loaded_at": loaded_at,
            "previous": previous[-1].date,
            "full_bytes": str(full.stat().st_size),
        }
        kv = ", ".join(f"'{META}{k}': '{v}'" for k, v in facts.items() if "'" not in v)
        con.execute(
            f"""
            COPY (
                SELECT n.*, CASE WHEN p.{KEY} IS NULL THEN 'added' ELSE 'changed' END
                       AS {CHANGE_COLUMN}
                FROM {READ} n LEFT JOIN prev p ON p.{KEY} = n.{KEY}
                WHERE p.{KEY} IS NULL OR ({new_cols}) IS DISTINCT FROM ({old_cols})
                UNION ALL BY NAME
                SELECT p.{KEY}, 'removed' AS {CHANGE_COLUMN}, DATE '{date}' AS _snapshot_date,
                       '{sha}' AS _source_sha256, TIMESTAMPTZ '{loaded_at}' AS _loaded_at
                FROM prev p ANTI JOIN {READ} n ON n.{KEY} = p.{KEY}
                ORDER BY {KEY}
            ) TO '{part}' (FORMAT parquet, COMPRESSION zstd, KV_METADATA {{{kv}}})
            """,
            [str(full), str(full)],
        )  # nosec: names quoted from the schema; date, hash and time from our own load
        counts = dict(
            con.execute(
                f"SELECT {CHANGE_COLUMN}, count(*) FROM {READ} GROUP BY 1",
                [str(part)],
            ).fetchall()
        )
        if set(facts) - {k.removeprefix(META) for k in metadata(part)}:
            part.unlink()
            raise ChangesMismatch("the change file's metadata was not written")
        files = [str(c.path) for c in previous] + [str(part)]
        rebuilt = f"""
            SELECT *, DATE '{date}' AS _snapshot_date, ? AS _source_sha256,
                   ?::TIMESTAMPTZ AS _loaded_at
            FROM ({state_sql([Path(f) for f in files], columns)})
        """  # nosec: as above
        same = fingerprint(con, rebuilt, [sha, loaded_at, files]) == fingerprint(
            con, "SELECT * FROM read_parquet(?, hive_partitioning = false)", [str(full)]
        )
        if not same:
            part.unlink()
            raise ChangesMismatch(f"the changes for {date} did not rebuild the copy exactly")
        part.rename(out)
    return {k: counts.get(k, 0) for k in ("added", "changed", "removed")}


# Columns never stored. Copies of the file from before 2026 carry consumers' own written accounts;
# the CFPB withdrew them, so Grumble drops them on load rather than keep personal stories.
DROPPED_COLUMNS = {"consumer_complaint_narrative"}


def previous_rows(bronze_dir: Path, snapshot_date: str) -> int | None:
    """Complaints in the newest stored copy before snapshot_date, or None if this copy isn't the
    newest (a backfilled older copy is expected to be smaller) or there is no earlier one."""
    stored = copies(bronze_dir)
    earlier = [c for c in stored if c.date < snapshot_date]
    if not earlier or any(c.date > snapshot_date for c in stored):
        return None
    return copy_rows(earlier[-1].path)


def load_snapshot(
    snapshot_dir: Path,
    bronze_dir: Path,
    max_drop_share: float = MAX_DROP_SHARE,
    as_changes: bool = True,
) -> BronzeResult:
    """Convert raw/bulk/<date>/complaints.csv.zip to bronze/complaints/snapshot_date=<date>/:
    in full if it is the first copy (or as_changes is off), otherwise as the changes since the
    copy before.

    Refuses (ShrunkCopy) a newest copy with more than max_drop_share fewer rows than the last,
    and (BackfillRefused) a copy older than a later one stored as changes."""
    manifest = json.loads((snapshot_dir / "manifest.json").read_text())
    stored = copies(bronze_dir) if as_changes else []
    later = [c for c in stored if c.date > manifest["snapshot_date"]]
    if any(c.changes for c in later):
        raise BackfillRefused(
            f"copy of {manifest['snapshot_date']} is older than copies stored as changes against"
            " each other; adding it would change what they mean"
        )
    earlier = [c for c in stored if c.date < manifest["snapshot_date"]]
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
        counted = con.execute(
            "SELECT count(*) FROM read_parquet(?, hive_partitioning = false)", [str(part_path)]
        ).fetchone()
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
        if earlier and not later:
            try:
                changes = write_changes(part_path, chain(stored, earlier[-1].date), out_path)
            finally:  # kept or refused, the full copy is not: nothing left looks finished
                part_path.unlink(missing_ok=True)
                if not out_path.exists():
                    shutil.rmtree(out_dir, ignore_errors=True)
            return BronzeResult(out_path, rows, new_columns, changes)
        part_path.rename(out_path)

    return BronzeResult(path=out_path, rows=rows, new_columns=new_columns)
