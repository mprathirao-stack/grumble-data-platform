"""`grumble dev-copy` fills the dev folder from production without ever writing to production."""

import os
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pytest

from grumble import devcopy, lake
from grumble.sample import EARLIER, TODAY, dbt_build, fixture_api_hits, land, pull_api


@pytest.fixture(scope="module")
def prod(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A production folder built from the sample, as the scheduled run leaves it."""
    root = tmp_path_factory.mktemp("prod")
    data = root / "data"
    land(data, EARLIER, "2026-11-25")
    land(data, TODAY, "2026-12-09")
    same_day = data / "check" / "complaints" / "snapshot_date=2026-12-09"
    same_day.mkdir(parents=True)
    (same_day / "complaints.parquet").write_bytes(
        (data / "bronze/complaints/snapshot_date=2026-12-09/complaints.parquet").read_bytes()
    )
    pull_api(data, fixture_api_hits(TODAY), datetime(2026, 12, 9, 20, tzinfo=UTC))
    dbt_build(data, root / "target", root / "logs")
    return data


def tables(warehouse: Path) -> dict[str, list[tuple]]:
    with duckdb.connect(str(warehouse), read_only=True) as con:
        names = con.sql(
            "select table_schema || '.' || table_name from information_schema.tables order by 1"
        ).fetchall()
        return {n: con.sql(f"select * from {n} order by all").fetchall() for (n,) in names}


def test_dev_gets_the_warehouse_the_bronze_files_and_its_own_lake(prod: Path, tmp_path: Path):
    dev = tmp_path / "data-dev"
    catalog_before = (prod / "catalog.db").read_bytes()

    summary = devcopy.copy_to_dev(prod, dev)

    assert summary.bronze_files == 2
    assert tables(dev / "warehouse.duckdb") == tables(prod / "warehouse.duckdb")
    # bronze files are shared, not copied: they are never rewritten once landed
    for snapshot in ("2026-11-25", "2026-12-09"):
        part = Path("bronze/complaints", f"snapshot_date={snapshot}", "complaints.parquet")
        assert os.path.samefile(dev / part, prod / part)
    # the lake is dev's own: its catalog points at dev's files, and production's is untouched
    history = lake.history(dev)
    assert history is not None
    assert [c["release"] for c in history["commits"]] == ["2026-11-25", "2026-12-09"]
    assert str(prod) not in (dev / "catalog.db").read_bytes().decode(errors="ignore")
    assert (prod / "catalog.db").read_bytes() == catalog_before
    # the raw manifests come along, so dev's `fetch` knows which release it already has
    assert (dev / "raw/bulk/2026-12-09/manifest.json").exists()
    assert not (dev / "raw/bulk/2026-12-09/complaints.csv.zip").exists()
    # the same-day check copy is copied, not linked: the daily run replaces it
    check = Path("check/complaints/snapshot_date=2026-12-09/complaints.parquet")
    assert (dev / check).exists() and not os.path.samefile(dev / check, prod / check)


def test_dev_copy_builds_and_tests_cleanly(prod: Path, tmp_path: Path):
    dev = tmp_path / "data-dev"
    devcopy.copy_to_dev(prod, dev)
    dbt_build(dev, tmp_path / "target", tmp_path / "logs")  # every model and test, on the copy


def test_it_refuses_to_copy_a_folder_onto_itself(prod: Path):
    with pytest.raises(devcopy.DevCopyError, match="same folder"):
        devcopy.copy_to_dev(prod, prod)


def test_it_refuses_to_overwrite_dev_unless_asked(prod: Path, tmp_path: Path):
    dev = tmp_path / "data-dev"
    devcopy.copy_to_dev(prod, dev)
    with pytest.raises(devcopy.DevCopyError, match="--replace"):
        devcopy.copy_to_dev(prod, dev)
    devcopy.copy_to_dev(prod, dev, replace=True)
    assert lake.history(dev) is not None


def test_it_stops_while_the_scheduled_run_writes(prod: Path, tmp_path: Path):
    """A run holding the production warehouse open for writing makes the copy stop, not guess."""
    with (
        duckdb.connect(str(prod / "warehouse.duckdb")),
        pytest.raises(devcopy.DevCopyError, match="in use"),
    ):
        devcopy.copy_to_dev(prod, tmp_path / "data-dev")
