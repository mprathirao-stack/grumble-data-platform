"""FDIC deposits: every active bank's total deposits, from the FDIC's BankFind API (#55).

Banks report their deposits each quarter, so a copy is fetched about once a week and kept as
bronze/fdic/<date>/institutions.jsonl. The newest copy is loaded into the warehouse as
bronze_fdic.institutions. The data is public (FDIC, a US government agency).
"""

import json
from datetime import UTC, date, datetime
from pathlib import Path

import duckdb
import httpx
from pydantic import BaseModel

from grumble.ingest.bulk import USER_AGENT

API = "https://api.fdic.gov/banks/"
FIELDS = "CERT,NAME,DEP,NAMEHCR,RSSDHCR,REPDTE,STALP"
PAGE = 5000
# A copy with fewer banks than this share of the last copy is treated as a broken fetch.
MIN_SHARE_OF_LAST = 0.9


class Institution(BaseModel):
    """One active bank, as the FDIC reports it. Deposits are in thousands of dollars."""

    CERT: int
    NAME: str
    DEP: int | None = None
    NAMEHCR: str | None = None  # the holding company, when there is one
    RSSDHCR: str | None = None
    REPDTE: str | None = None  # the quarter-end the figures are for, MM/DD/YYYY
    STALP: str | None = None


def client() -> httpx.Client:
    return httpx.Client(base_url=API, headers={"User-Agent": USER_AGENT}, timeout=60)


def copies(bronze_dir: Path) -> list[Path]:
    """The fetched copies, oldest first (one folder per day, named YYYY-MM-DD)."""
    return sorted(p.parent for p in bronze_dir.glob("*/institutions.jsonl"))


def fetch(
    bronze_dir: Path, http: httpx.Client, *, now: datetime | None = None, every_days: int = 0
) -> Path | None:
    """Fetch every active bank into bronze_dir/<today>/; None if the last copy is recent."""
    now = now or datetime.now(UTC)
    previous = copies(bronze_dir)
    if (
        previous
        and every_days
        and ((now.date() - date.fromisoformat(previous[-1].name)).days < every_days)
    ):
        return None
    banks: list[Institution] = []
    while True:
        response = http.get(
            "institutions",
            params={
                "filters": "ACTIVE:1",
                "fields": FIELDS,
                "sort_by": "CERT",
                "sort_order": "ASC",
                "limit": PAGE,
                "offset": len(banks),
            },
        )
        response.raise_for_status()
        body = response.json()
        page = [Institution.model_validate(row["data"]) for row in body["data"]]
        banks += page
        if not page or len(banks) >= body["meta"]["total"]:
            break
    if previous:
        before = sum(1 for _ in (previous[-1] / "institutions.jsonl").open())
        if len(banks) < MIN_SHARE_OF_LAST * before:
            raise RuntimeError(
                f"the FDIC listed {len(banks)} banks, the last copy had {before}: "
                "not saving a copy that may be incomplete"
            )
    folder = bronze_dir / now.date().isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    lines = "".join(json.dumps(b.model_dump()) + "\n" for b in banks)
    (folder / "institutions.jsonl").write_text(lines)
    return folder


def load(bronze_dir: Path, warehouse: Path) -> int:
    """Replace bronze_fdic.institutions with the newest copy; return its rows."""
    found = copies(bronze_dir)
    if not found:
        raise FileNotFoundError(f"no FDIC copy in {bronze_dir}; run `grumble fdic`")
    with duckdb.connect(str(warehouse)) as con:
        con.execute("create schema if not exists bronze_fdic")
        con.execute(
            "create or replace table bronze_fdic.institutions as "
            "select *, cast(? as date) as _copy_date "
            "from read_json(?, format = 'newline_delimited', columns = ?)",
            [found[-1].name, str(found[-1] / "institutions.jsonl"), _COLUMNS],
        )
        [(rows,)] = con.execute("select count(*) from bronze_fdic.institutions").fetchall()
    return int(rows)


_COLUMNS = {
    "CERT": "integer",
    "NAME": "varchar",
    "DEP": "bigint",
    "NAMEHCR": "varchar",
    "RSSDHCR": "varchar",
    "REPDTE": "varchar",
    "STALP": "varchar",
}
