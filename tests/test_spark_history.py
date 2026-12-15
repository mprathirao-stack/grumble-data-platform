"""The PySpark history job builds exactly dbt's dim_complaint_history (#65).

The fixture lake has two copies, the second stored as changes and with one complaint removed, so
the job meets added, changed and removed rows. Sail runs when the bench group is installed; Spark
when Java 17 or later is there too (CI's engines job, which sets GRUMBLE_REQUIRE_SPARK).
"""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

from grumble import engines, spark_history
from grumble.sample import EARLIER, TODAY, dbt_build, land


@pytest.fixture(scope="module")
def warehouse(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("history")
    data = root / "data"
    land(data, EARLIER, "2026-11-25")
    land(data, TODAY, "2026-12-09")  # stored as its changes against the first
    dbt_build(data, root / "target", root / "logs")
    return data / "warehouse.duckdb"


def job(engine: str, warehouse: Path, tmp_path: Path) -> dict:
    """The job as its own process, as it is run by hand."""
    out = tmp_path / "timings.json"
    done = subprocess.run(
        [
            sys.executable, "-m", "grumble.spark_history",
            "--engine", engine, "--warehouse", str(warehouse), "--work", str(tmp_path / "work"),
            "--out", str(out), "--label", "fixture",
        ],
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert out.exists(), done.stdout[-2000:] + done.stderr[-2000:]
    result = json.loads(out.read_text())[f"{engine}/fixture"]
    record(result)
    return result


def record(result: dict) -> None:
    """In CI, the timings go in the job's summary page."""
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write(
                f"| history job | {result['engine']} {result['version']} | fixture |"
                f" {result['job_s']} s | {result['startup_s']} s | {result['job_rows']} rows |"
                f" identical: {result['identical']} |\n"
            )


def test_a_changed_row_is_caught(warehouse: Path, tmp_path: Path):
    """The check itself: one altered row shows up once on each side."""
    built = tmp_path / "built"
    built.mkdir()
    with duckdb.connect(str(warehouse), read_only=True) as con:
        # nosec: fixed test SQL, nothing from outside; the path is a bound parameter
        con.execute(
            "COPY (SELECT * EXCLUDE (_model_checksum, _copies_key) REPLACE ("
            " CASE WHEN version_hash = (SELECT min(version_hash) FROM gold.dim_complaint_history)"
            " THEN 'changed' ELSE company END AS company) FROM gold.dim_complaint_history) TO ?",
            [str(built / "part.parquet")],
        )
    found = spark_history.differences(warehouse, built)
    assert found["job_rows"] == found["dbt_rows"] > 0
    assert (found["only_in_job"], found["only_in_dbt"]) == (1, 1)


def test_the_fixture_history_has_every_kind_of_row(warehouse: Path):
    with duckdb.connect(str(warehouse), read_only=True) as con:
        changes = dict(
            con.execute(
                "SELECT change, count(*) FROM silver.stg_complaint_changes GROUP BY 1"
            ).fetchall()
        )
        removed = con.execute(
            "SELECT count(*) FROM gold.dim_complaint_history WHERE is_removed"
        ).fetchall()
    assert set(changes) == {"added", "changed", "removed"}
    assert removed[0][0] >= 1


@pytest.mark.skipif(not importlib.util.find_spec("pysail"), reason="needs uv sync --group bench")
def test_on_sail_the_job_builds_dbts_history_exactly(warehouse: Path, tmp_path: Path):
    result = job("sail", warehouse, tmp_path)
    assert result["identical"], result
    assert result["job_rows"] == result["dbt_rows"] > 0


def test_on_spark_the_same_job_builds_dbts_history_exactly(warehouse: Path, tmp_path: Path):
    ready = importlib.util.find_spec("pyspark") and (engines.java_major() or 0) >= 17
    if not ready:
        assert not os.environ.get("GRUMBLE_REQUIRE_SPARK"), "Spark must run here"
        pytest.skip("Spark needs the bench group and Java 17 or later (CI's engines job)")
    result = job("spark", warehouse, tmp_path)
    assert result["identical"], result
    assert result["job_rows"] == result["dbt_rows"] > 0
