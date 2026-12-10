"""The Iceberg bronze table: registering files, schema evolution, the version hint, time travel."""

from pathlib import Path

import duckdb

from grumble import lake


def bronze_file(data: Path, release: str, ids: list[int], extra: bool = False) -> Path:
    """A tiny bronze file shaped like the real ones; `extra` adds a pre-2026 column."""
    folder = data / "bronze" / "complaints" / f"snapshot_date={release}"
    folder.mkdir(parents=True)
    path = folder / "complaints.parquet"
    disputed = ", 'No' AS consumer_disputed" if extra else ""
    duckdb.sql(
        f"""
        COPY (SELECT cast(i AS varchar) AS complaint_id, 'Mortgage' AS product{disputed},
                     DATE '{release}' AS _snapshot_date
              FROM unnest({ids}) t(i))
        TO '{path}' (FORMAT parquet)
        """
    )
    return path


def scan(data: Path, snapshot_id: str | None = None, column: str = "complaint_id") -> list[tuple]:
    """Read the table the way dbt does (DuckDB, through the version hint): rows per release, and
    how many have `column` filled in."""
    at = f", snapshot_from_id = {snapshot_id}" if snapshot_id else ""
    con = duckdb.connect()
    con.sql("INSTALL iceberg; LOAD iceberg")
    return con.sql(
        f"""
        SELECT _snapshot_date::varchar, count(*), count({column})
        FROM iceberg_scan('{data}/bronze/complaints',
                          version_name_format = '%s%s.metadata.json'{at})
        GROUP BY 1 ORDER BY 1
        """
    ).fetchall()


def test_each_release_is_one_commit_and_registering_again_adds_nothing(tmp_path):
    bronze_file(tmp_path, "2026-12-09", [1, 2, 3])
    assert [(r.release, r.rows) for r in lake.register(tmp_path)] == [("2026-12-09", 3)]
    assert lake.register(tmp_path) == []

    info = lake.history(tmp_path)
    assert info is not None
    assert [(c["release"], c["added_rows"], c["total_rows"]) for c in info["commits"]] == [
        ("2026-12-09", 3, 3)
    ]


def test_an_older_file_with_more_columns_widens_the_schema(tmp_path):
    # the real order: today's file first, then an older copy backfilled from the archive
    bronze_file(tmp_path, "2026-12-09", [1, 2, 3])
    lake.register(tmp_path)
    bronze_file(tmp_path, "2025-12-07", [1, 2], extra=True)
    lake.register(tmp_path)

    info = lake.history(tmp_path)
    assert info is not None
    assert info["schemas"] == 2  # the original, and the one with consumer_disputed
    assert [c["release"] for c in info["commits"]] == ["2026-12-09", "2025-12-07"]
    # the newer rows read the added column as null
    assert scan(tmp_path, column="consumer_disputed") == [
        ("2025-12-07", 2, 2),
        ("2026-12-09", 3, 0),
    ]


def test_time_travel_reads_the_table_as_it_was(tmp_path):
    bronze_file(tmp_path, "2026-12-09", [1, 2, 3])
    lake.register(tmp_path)
    bronze_file(tmp_path, "2026-12-10", [1, 2, 3, 4])
    lake.register(tmp_path)

    info = lake.history(tmp_path)
    assert info is not None
    first = info["commits"][0]["snapshot_id"]
    assert scan(tmp_path, snapshot_id=first) == [("2026-12-09", 3, 3)]
    assert scan(tmp_path) == [("2026-12-09", 3, 3), ("2026-12-10", 4, 4)]


def test_no_table_yet_means_no_history(tmp_path):
    assert lake.register(tmp_path) == []
    assert lake.history(tmp_path) is None
