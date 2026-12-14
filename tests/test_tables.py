"""The table downloads (#38): files, index, specs, and the size rule for CSV."""

import gzip
import json
from pathlib import Path

import duckdb
import jsonschema
import pytest

from grumble import tables

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = json.loads((ROOT / "contracts" / "table-index.schema.json").read_text())


def warehouse(company_rows: int = 2) -> duckdb.DuckDBPyConnection:
    """A tiny warehouse with synthetic tables, shaped like the real ones."""
    con = duckdb.connect()
    con.execute("create schema gold; create schema reference; create schema silver")
    con.execute(
        "create table gold.dim_company as select * from (values ('ada', 'Ada Lending', 120),"
        " ('rex', 'Rex Servicing', 45)) t(company_key, company_name, complaints)"
        f" limit {company_rows}"
    )
    con.execute(
        "create table gold.agg_company_month as select 'ada' as company_key,"
        " date '2026-01-01' + to_months(i::int) as month_start, 10 + i as complaints"
        " from range(12) r(i)"
    )
    con.execute("create table gold.fct_complaints as select 1 as complaint_id")
    con.execute("create table reference.us_states as select 'IL' as state, '17' as state_fips")
    con.execute("create table silver.stg_hidden as select 1 as x")  # never published
    return con


def manifest(tmp_path: Path) -> Path:
    node = {
        "resource_type": "model",
        "schema": "gold",
        "name": "dim_company",
        "description": "One row per company.",
        "config": {"meta": {"spec": {"grain": "A company.", "freshness": "Daily."}}},
        "columns": {"company_name": {"description": "The name."}},
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({"nodes": {"model.grumble.dim_company": node}}))
    return path


def test_every_gold_and_reference_table_is_written_with_an_index(tmp_path: Path):
    out = tmp_path / "site"
    written = tables.publish(warehouse(), manifest(tmp_path), out, 5_000_000)
    index = json.loads((out / "tables" / "index.json").read_text())
    jsonschema.validate(index, CONTRACT)
    names = [f"{t['schema']}.{t['name']}" for t in index["tables"]]
    assert names == ["gold.agg_company_month", "gold.dim_company", "reference.us_states"]
    for t in index["tables"]:
        for f in t["files"]:
            assert (out / f["path"]).stat().st_size == f["bytes"]
    assert len(written) == 2 * len(names) + 1
    company = index["tables"][1]
    assert (company["rows"], company["grain"], company["freshness"]) == (2, "A company.", "Daily.")
    assert company["columns"][1] == {
        "name": "company_name", "type": "VARCHAR", "description": "The name."
    }  # fmt: skip
    parquet = out / company["files"][0]["path"]
    assert duckdb.connect().execute(f"select count(*) from '{parquet}'").fetchall() == [(2,)]
    assert index["not_published"] == [
        {"name": "fct_complaints", "rows": 1, "reason": tables.NOT_PUBLISHED["fct_complaints"]}
    ]


def test_a_csv_over_the_limit_is_gzipped(tmp_path: Path):
    out = tmp_path / "site"
    tables.publish(warehouse(), manifest(tmp_path), out, max_bytes=100)
    index = json.loads((out / "tables" / "index.json").read_text())
    month = next(t for t in index["tables"] if t["name"] == "agg_company_month")
    csv = next(f for f in month["files"] if f["format"] == "csv")
    assert csv["path"].endswith(".csv.gz")
    text = gzip.decompress((out / csv["path"]).read_bytes()).decode()
    assert text.splitlines()[0] == "company_key,month_start,complaints"
    assert len(text.splitlines()) == 13


def test_a_table_dropped_from_the_warehouse_leaves_no_file_behind(tmp_path: Path):
    out = tmp_path / "site"
    tables.publish(warehouse(), manifest(tmp_path), out, 5_000_000)
    con = warehouse()
    con.execute("drop table reference.us_states")
    tables.publish(con, manifest(tmp_path), out, 5_000_000)
    assert not list((out / "tables").glob("reference.*"))


def test_no_manifest_means_empty_descriptions(tmp_path: Path):
    out = tmp_path / "site"
    tables.publish(warehouse(), tmp_path / "missing.json", out, 5_000_000)
    index = json.loads((out / "tables" / "index.json").read_text())
    assert all(t["description"] == "" and t["grain"] is None for t in index["tables"])


@pytest.mark.parametrize("name", ["fct_complaints", "dim_complaint_history"])
def test_the_complaint_level_tables_say_how_to_get_them(name: str):
    assert "README" in tables.NOT_PUBLISHED[name]
