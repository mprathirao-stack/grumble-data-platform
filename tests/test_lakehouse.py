"""The lake on S3 storage behind an Iceberg REST catalog builds exactly what the file lake builds
(#66).

The end-to-end tests start their own lakehouse (Postgres, SeaweedFS, Lakekeeper) in a temporary
folder on ports beside the default ones, land the two fixture copies through it, build with dbt,
and compare every silver and gold table with a build from the same copies in plain files. They
need the programs from scripts/lakehouse-install.sh; CI's lakehouse job installs them and sets
GRUMBLE_REQUIRE_LAKEHOUSE, so there they can't be skipped.
"""

import os
import shutil
from collections.abc import Iterator
from pathlib import Path

import duckdb
import pyarrow.fs as pafs
import pytest

from grumble import lake, lakehouse
from grumble.sample import EARLIER, TODAY, dbt_build, land

TEST_PORT_BASE = "18400"
COPIES = [(EARLIER, "2026-11-25"), (TODAY, "2026-12-09")]


def test_every_port_is_different():
    ports = lakehouse.Ports(18300)
    opened = [ports.postgres, ports.s3, ports.catalog, ports.catalog_metrics, ports.master,
              ports.volume, ports.filer, ports.admin]  # fmt: skip
    assert len(set(opened)) == len(opened)


def test_off_by_default(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.delenv("GRUMBLE_CATALOG", raising=False)
    assert not lakehouse.is_on()
    assert lakehouse.dbt_env() == {}
    data = tmp_path / "data"
    land(data, EARLIER, "2026-11-25")
    table = lake.catalog(data).load_table(lake.TABLE)
    path = lake.bronze_files(data)[0]
    assert lake.stored_path(table, path) == str(path.resolve())


def test_keys_are_made_once_and_private(tmp_path: Path):
    first = lakehouse.keys(tmp_path)
    assert lakehouse.keys(tmp_path) == first
    assert (tmp_path / "keys.json").stat().st_mode & 0o077 == 0
    assert first.secret_key != first.encryption_key


def installed() -> bool:
    if not (lakehouse.home() / "bin" / "lakekeeper").exists():
        return False
    try:
        lakehouse.postgres_bin()
    except FileNotFoundError:
        return False
    return True


@pytest.fixture(scope="module")
def running(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """A lakehouse of the tests' own, using the installed programs."""
    if not installed():
        assert not os.environ.get("GRUMBLE_REQUIRE_LAKEHOUSE"), "the lakehouse must run here"
        pytest.skip("needs scripts/lakehouse-install.sh (CI's lakehouse job)")
    own = tmp_path_factory.mktemp("lakehouse")
    (own / "bin").symlink_to(lakehouse.home() / "bin")
    if (lakehouse.home() / "postgres").exists():
        (own / "postgres").symlink_to(lakehouse.home() / "postgres")
    saved = {
        k: os.environ.get(k) for k in ("GRUMBLE_LAKEHOUSE_HOME", "GRUMBLE_LAKEHOUSE_PORT_BASE")
    }
    os.environ["GRUMBLE_LAKEHOUSE_HOME"] = str(own)
    os.environ["GRUMBLE_LAKEHOUSE_PORT_BASE"] = TEST_PORT_BASE
    try:
        lakehouse.up()
        yield own
    finally:
        lakehouse.down()
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


@pytest.fixture(scope="module")
def built(running: Path, tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """The fixture copies built twice: lake in files, and lake in the lakehouse."""
    root = tmp_path_factory.mktemp("built")
    out = {}
    for mode in ("file", "rest"):
        os.environ["GRUMBLE_CATALOG"] = mode
        try:
            data = root / mode
            for csv, day in COPIES:
                land(data, csv, day)
            dbt_build(data, root / f"{mode}-target", root / f"{mode}-logs")
            out[mode] = data
        finally:
            os.environ.pop("GRUMBLE_CATALOG", None)
    return out


def tables(con: duckdb.DuckDBPyConnection) -> list[str]:
    rows = con.execute(
        "SELECT table_schema || '.' || table_name FROM information_schema.tables"
        " WHERE table_schema IN ('silver', 'gold') AND table_type = 'BASE TABLE' ORDER BY 1"
    ).fetchall()
    return [r[0] for r in rows]


def test_the_lakes_files_are_in_the_bucket(built: dict[str, Path]):
    os.environ["GRUMBLE_CATALOG"] = "rest"
    try:
        table = lake.catalog(built["rest"]).load_table(lake.TABLE)
        stored = table.inspect.files().column("file_path").to_pylist()
    finally:
        os.environ.pop("GRUMBLE_CATALOG", None)
    assert len(stored) == len(COPIES)
    assert all(p.startswith("s3://lake/warehouse/") for p in stored)
    k = lakehouse.keys()
    s3 = pafs.S3FileSystem(
        access_key=k.access_key, secret_key=k.secret_key, region=lakehouse.REGION,
        endpoint_override=lakehouse.s3_endpoint(), scheme="http", force_virtual_addressing=False,
    )  # fmt: skip
    for p in stored:
        assert s3.get_file_info(p.removeprefix("s3://")).size > 0
    # nothing in the file lake's place: no SQLite catalog, no table folder
    assert not (built["rest"] / "catalog.db").exists()
    assert not (built["rest"] / "bronze" / "complaints" / "metadata").exists()


def test_the_lake_history_reads_through_the_catalog(built: dict[str, Path]):
    os.environ["GRUMBLE_CATALOG"] = "rest"
    try:
        info = lake.history(built["rest"])
    finally:
        os.environ.pop("GRUMBLE_CATALOG", None)
    assert info is not None
    assert [c["release"] for c in info["commits"]] == [day for _, day in COPIES]


def test_dbt_builds_exactly_the_same_tables_from_either_lake(built: dict[str, Path]):
    with duckdb.connect(str(built["file"] / "warehouse.duckdb"), read_only=True) as con:
        con.execute("ATTACH ? AS rest (READ_ONLY)", [str(built["rest"] / "warehouse.duckdb")])
        names = tables(con)
        assert "gold.dim_complaint_history" in names
        differ = {}
        for name in names:
            schema, table = name.split(".")
            # nosec (these lines): the names come from DuckDB's own list of its tables
            a = f"SELECT * FROM {schema}.{table}"
            b = f"SELECT * FROM rest.{schema}.{table}"
            both = f"({a} EXCEPT ALL {b}) UNION ALL ({b} EXCEPT ALL {a})"
            n = con.execute(f"SELECT count(*) FROM ({both})").fetchall()  # nosec: as above
            if n[0][0]:
                differ[name] = n[0][0]
    assert differ == {}


def test_time_travel_reads_an_older_commit_through_the_catalog(
    built: dict[str, Path], tmp_path: Path
):
    os.environ["GRUMBLE_CATALOG"] = "rest"
    try:
        info = lake.history(built["rest"])
        assert info is not None
        first = info["commits"][0]["snapshot_id"]
        data = tmp_path / "data"
        shutil.copytree(built["rest"], data, ignore=shutil.ignore_patterns("warehouse.duckdb*"))
        dbt_build(data, tmp_path / "target", tmp_path / "logs", f"{{lake_snapshot_id: {first}}}")
    finally:
        os.environ.pop("GRUMBLE_CATALOG", None)
    with duckdb.connect(str(data / "warehouse.duckdb"), read_only=True) as con:
        days = con.execute("SELECT snapshot_date::varchar FROM silver.stg_copies").fetchall()
    assert days == [(COPIES[0][1],)]
