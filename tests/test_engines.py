"""The engine benchmark's queries give the same answers on every engine (#33).

DuckDB and Polars always run. Sail runs when the bench group is installed (uv sync --group bench),
and Spark too when Java 17 or later is there: CI's `engines` job installs both.
"""

import importlib.util
import os
from pathlib import Path

import pytest

from grumble import engines
from grumble.sample import EARLIER, TODAY, land


@pytest.fixture(scope="module")
def copies(tmp_path_factory: pytest.TempPathFactory) -> tuple[str, str]:
    # each in its own lake, so both are stored in full, like the copies the benchmark picks
    found = []
    for csv, day in ((EARLIER, "2026-11-25"), (TODAY, "2026-12-09")):
        data = tmp_path_factory.mktemp("lake")
        land(data, csv, day)
        found.append(
            str(data / "bronze" / "complaints" / f"snapshot_date={day}" / "complaints.parquet")
        )
    return found[0], found[1]


@pytest.fixture(autouse=True)
def small_companies_count(monkeypatch):
    monkeypatch.setenv("GRUMBLE_BENCH_BIG_COMPANY", "2")  # the fixture's companies are small


def answers(engine: str, copies: tuple[str, str]) -> dict[str, list]:
    """Each query in its own process, as the benchmark runs it: a PySpark process that has spoken
    to Sail (Spark Connect) can't start a local Spark session afterwards."""
    return {q: engines.measure(engine, q, *copies)["rows"] for q in engines.QUERIES}


def test_duckdbs_answers_are_the_expected_ones(copies):
    found = answers("duckdb", copies)
    assert sum(n for *_, n in found["by_product_year"]) == 4  # every complaint, once
    on_time = {company: (n, ok) for company, n, ok in found["company_on_time"]}
    assert on_time["EXAMPLE BANK N.A."] == (2, 2)  # 2 complaints, both answered on time
    assert on_time["DEMO RECOVERY INC."] == (1, 0)
    # only EXAMPLE BANK has 2 or more: one complaint in MA, one with no state
    assert found["big_company_states"] == [[None, 1], ["MA", 1]]
    # the newest row of each complaint in either copy: 4 today, 1 only in the earlier copy
    assert sum(n for _, n in found["latest_per_complaint"]) == 5


def test_polars_agrees_with_duckdb(copies):
    assert answers("polars", copies) == answers("duckdb", copies)


@pytest.mark.skipif(not importlib.util.find_spec("pysail"), reason="needs uv sync --group bench")
def test_sail_runs_the_pyspark_code_and_agrees(copies):
    assert answers("sail", copies) == answers("duckdb", copies)


def test_spark_runs_the_same_pyspark_code_and_agrees(copies):
    ready = importlib.util.find_spec("pyspark") and (engines.java_major() or 0) >= 17
    if not ready:
        # CI's engines job sets this, so Spark can't be skipped there without anyone noticing
        assert not os.environ.get("GRUMBLE_REQUIRE_SPARK"), "Spark must run here"
        pytest.skip("Spark needs the bench group and Java 17 or later (CI's engines job)")
    assert answers("spark", copies) == answers("duckdb", copies)


def test_one_run_reports_its_time_memory_and_answer(copies):
    measured = engines.measure("duckdb", "company_on_time", *copies)
    assert measured["query_s"] > 0 and measured["startup_s"] > 0
    assert measured["peak_bytes"] > 10_000_000  # a Python process with DuckDB loaded
    assert ["EXAMPLE BANK N.A.", 2, 2] in measured["rows"]


def test_java_versions_are_read_both_ways(monkeypatch, tmp_path: Path):
    def fake_java(text: str) -> None:
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir(exist_ok=True)
        java = bin_dir / "java"
        java.write_text(f"#!/bin/sh\necho '{text}' >&2\n")
        java.chmod(0o755)
        monkeypatch.setenv("JAVA_HOME", str(tmp_path))

    fake_java('openjdk version "1.8.0_514"')
    assert engines.java_major() == 8
    fake_java('openjdk version "21.0.8" 2025-07-15 LTS')
    assert engines.java_major() == 21
