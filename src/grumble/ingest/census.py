"""State populations: the Census Bureau's yearly estimates for each state (#55).

The Census Bureau publishes a new "vintage" each December, with every state's population on July 1
of each year since the last census. A vintage is fetched once, kept as bronze/census/<vintage>.csv,
and the newest is loaded into the warehouse as bronze_census.state_population (one row per state
and year). The data is public (US Census Bureau).
"""

from datetime import UTC, datetime
from pathlib import Path

import duckdb
import httpx

from grumble.ingest.bulk import USER_AGENT

SITE = "https://www2.census.gov"
FIRST_VINTAGE = 2021  # the first vintage of the 2020-census decade


def url(vintage: int) -> str:
    return (
        f"/programs-surveys/popest/datasets/2020-{vintage}/state/totals/"
        f"NST-EST{vintage}-ALLDATA.csv"
    )


def client() -> httpx.Client:
    return httpx.Client(base_url=SITE, headers={"User-Agent": USER_AGENT}, timeout=60)


def copies(bronze_dir: Path) -> list[Path]:
    """The stored vintages, oldest first."""
    return sorted(bronze_dir.glob("NST-EST*.csv"))


def fetch(bronze_dir: Path, http: httpx.Client, *, now: datetime | None = None) -> Path | None:
    """Store the newest vintage not yet stored; None when there is nothing newer.

    Tries this year's vintage, then each year before, down to the newest one already stored.
    """
    now = now or datetime.now(UTC)
    stored = {int(p.stem.removeprefix("NST-EST")[:4]) for p in copies(bronze_dir)}
    newest_stored = max(stored, default=FIRST_VINTAGE - 1)
    for vintage in range(now.year, newest_stored, -1):
        response = http.get(url(vintage))
        if response.status_code == 404:
            continue
        response.raise_for_status()
        if not response.text.startswith("SUMLEV,"):
            raise RuntimeError(f"vintage {vintage} is not the expected CSV")
        bronze_dir.mkdir(parents=True, exist_ok=True)
        path = bronze_dir / f"NST-EST{vintage}.csv"
        path.write_bytes(response.content)
        return path
    return None


def load(bronze_dir: Path, warehouse: Path) -> int:
    """Replace bronze_census.state_population with the newest vintage; return its rows."""
    found = copies(bronze_dir)
    if not found:
        raise FileNotFoundError(f"no Census copy in {bronze_dir}; run `grumble census`")
    newest = found[-1]
    with duckdb.connect(str(warehouse)) as con:
        con.execute("create schema if not exists bronze_census")
        # one row per state and year, from the POPESTIMATE<year> columns of the state rows (040)
        con.execute(
            """
            create or replace table bronze_census.state_population as
            select STATE::varchar as state_fips, NAME as state_name,
                   cast(right(column_name, 4) as integer) as year,
                   cast(population as bigint) as population,
                   ? as _vintage
            from (
                unpivot (
                    select * from read_csv(?, all_varchar = true) where SUMLEV = '040'
                )
                on columns('^POPESTIMATE[0-9]{4}$')
                into name column_name value population
            )
            """,
            [newest.stem.removeprefix("NST-EST"), str(newest)],
        )
        [(rows,)] = con.execute("select count(*) from bronze_census.state_population").fetchall()
    return int(rows)
