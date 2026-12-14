"""Fair comparisons (#55): the FDIC and Census sources, and matching banks to complaint names."""

import json
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import httpx
import pytest

from grumble import fair
from grumble.ingest import census, fdic

NOW = datetime(2026, 12, 14, tzinfo=UTC)


def fdic_api(banks: list[dict]) -> httpx.Client:
    """A fake BankFind API that pages through `banks`."""

    def handle(request: httpx.Request) -> httpx.Response:
        offset, limit = int(request.url.params["offset"]), int(request.url.params["limit"])
        page = [{"data": b} for b in banks[offset : offset + limit]]
        return httpx.Response(200, json={"meta": {"total": len(banks)}, "data": page})

    return httpx.Client(base_url=fdic.API, transport=httpx.MockTransport(handle))


BANKS = [
    {
        "CERT": 1,
        "NAME": "Ada Bank, N.A.",
        "DEP": 50_000_000,
        "NAMEHCR": "ADA FINL CORP",
        "RSSDHCR": "11",
        "REPDTE": "09/30/2026",
        "STALP": "IL",
    },
    {"CERT": 2, "NAME": "Bank of China", "STALP": "NY"},  # a branch with no deposits or date
]


def test_fdic_fetch_pages_and_loads(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(fdic, "PAGE", 1)  # one bank per page, so paging is exercised
    folder = fdic.fetch(tmp_path / "fdic", fdic_api(BANKS), now=NOW)
    assert folder is not None and folder.name == "2026-12-14"
    assert fdic.load(tmp_path / "fdic", tmp_path / "w.duckdb") == 2
    # a copy from today is recent enough
    assert fdic.fetch(tmp_path / "fdic", fdic_api(BANKS), now=NOW, every_days=7) is None


def test_fdic_refuses_a_copy_much_smaller_than_the_last(tmp_path: Path):
    fdic.fetch(tmp_path, fdic_api(BANKS * 10), now=datetime(2026, 12, 1, tzinfo=UTC))
    with pytest.raises(RuntimeError, match="may be incomplete"):
        fdic.fetch(tmp_path, fdic_api(BANKS), now=NOW)


CSV = (
    "SUMLEV,REGION,DIVISION,STATE,NAME,ESTIMATESBASE2020,POPESTIMATE2024,POPESTIMATE2025\n"
    "010,0,0,00,United States,1,2,3\n"
    "040,2,3,17,Illinois,12800000,12700000,12719141\n"
    "040,1,1,50,Vermont,643000,648000,650000\n"
)


def census_site(vintages: dict[int, str]) -> httpx.Client:
    def handle(request: httpx.Request) -> httpx.Response:
        for v, text in vintages.items():
            if request.url.path == census.url(v):
                return httpx.Response(200, text=text)
        return httpx.Response(404)

    return httpx.Client(base_url=census.SITE, transport=httpx.MockTransport(handle))


def test_census_stores_the_newest_vintage_once_and_loads_states_by_year(tmp_path: Path):
    path = census.fetch(tmp_path, census_site({2025: CSV}), now=NOW)
    assert path is not None and path.name == "NST-EST2025.csv"
    assert census.fetch(tmp_path, census_site({2025: CSV}), now=NOW) is None  # nothing newer
    assert census.load(tmp_path, tmp_path / "w.duckdb") == 4  # 2 states x 2 years, no US row
    con = duckdb.connect(str(tmp_path / "w.duckdb"))
    assert con.sql(
        "select population from bronze_census.state_population"
        " where state_fips = '17' and year = 2025"
    ).fetchall() == [(12719141,)]


def test_census_rejects_a_page_that_is_not_the_csv(tmp_path: Path):
    with pytest.raises(RuntimeError, match="not the expected CSV"):
        census.fetch(tmp_path, census_site({2026: "<html>moved</html>"}), now=NOW)


def test_fdic_names_compare_like_complaint_names():
    assert fair.name_key("U S BCORP", fdic=True) == fair.name_key("U.S. BANCORP")
    assert fair.name_key("GOLDMAN SACHS GROUP INC THE", fdic=True) == fair.name_key(
        "Goldman Sachs Group, Inc., The"
    )


def test_a_shared_name_goes_to_a_far_bigger_bank_or_to_nobody():
    groups = fair.bank_groups(
        [
            (1, "First Ada Bank", "FIRST ADA BANCSHARES", "11", 200_000_000_000),
            (2, "First Ada Bank", "FIRST ADA BANCSHARES", "22", 1_000_000_000),
            (3, "Rex Bank", "REX CORP", "33", 5_000_000_000),
            (4, "Rex Bank", "REX HOLDINGS", "44", 4_000_000_000),
        ]
    )
    owners = fair.key_owners(groups)
    assert owners[fair.name_key("FIRST ADA BANK")] == "hc:11"  # 200 times the other
    assert fair.name_key("REX BANK") not in owners  # too close to call


def warehouse() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("create schema silver; create schema gold; create schema reference")
    con.execute(
        """
        create table silver.stg_bank_deposits as select * from (values
            (1, 'Ada Bank, N.A.', 'ADA FINL CORP', '11', 40e9::bigint, date '2026-09-30'),
            (2, 'Ada Card Bank', 'ADA FINL CORP', '11', 10e9::bigint, date '2026-09-30'),
            (3, 'Rex Savings Bank', 'REX HOLDINGS PLC', '22', 20e9::bigint, date '2026-09-30'),
            (4, 'Tiny Bank', null, null, 1e9::bigint, date '2026-06-30')
        ) t(fdic_cert, bank_name, holding_company, holding_company_rssd, deposits_usd, as_of)
        """
    )
    con.execute(
        """
        create table gold.dim_company as select * from (values
            ('k1', 'ADA FINANCIAL CORPORATION', false),
            ('k2', 'Ada Card Bank', false),
            ('k3', 'REX US HOLDINGS', false),
            ('k4', 'EQUIFAX, INC.', true)
        ) t(company_key, company_name, is_credit_bureau)
        """
    )
    months = [f"2025-{m:02d}-01" for m in range(1, 13)] + ["2026-01-01"]
    rows = []
    for m in months:
        rows += [
            f"(date '{m}', 'k1', 100)",
            f"(date '{m}', 'k2', 50)",
            f"(date '{m}', 'k3', 20)",
            f"(date '{m}', 'k4', 999)",
        ]
    con.execute(
        "create table gold.agg_company_month as select * from (values "
        + ", ".join(rows)
        + ") t(month_start, company_key, complaints)"
    )
    con.execute(
        """
        create table reference.bank_name_aliases as select * from (values
            ('REX US HOLDINGS', 'REX HOLDINGS PLC', 'its US arm')
        ) t(company_name, holding_company, reason)
        """
    )
    return con


def test_banks_per_billion_of_deposits():
    out = fair.banks(warehouse())
    assert out is not None
    assert (out["from"], out["to"]) == (
        "2025-01-01",
        "2025-12-01",
    )  # January 2026 is still arriving
    ada, rex = out["banks"]
    # two complaint names, one holding company: 12 months x 150 complaints over $50 billion
    assert ada["name"] == "ADA FINANCIAL CORPORATION"
    assert ada["complaints"] == 1800 and ada["per_billion"] == 36.0
    assert ada["complaint_names"] == ["ADA FINANCIAL CORPORATION", "Ada Card Bank"]
    # linked only by the reviewed alias
    assert rex["complaints"] == 240 and rex["per_billion"] == 12.0
    assert out["unmatched"] == 0  # Tiny Bank is under $10 billion, so it isn't counted
    json.dumps(out)  # publishable as it is


def test_no_fdic_data_means_no_bank_comparison():
    con = warehouse()
    con.execute("delete from silver.stg_bank_deposits")
    assert fair.banks(con) is None
