"""Fair comparisons (#55): states per 100,000 people, and banks per dollar of deposits.

Raw counts favour big states and big banks. States are compared per 100,000 residents for the newest
year with a Census estimate. Banks are compared per $1 billion of deposits over the last 12 full
months of complaints.

Only banks with at least $10 billion of deposits and 100 matched complaints are shown. Banks are
grouped under their holding company, as the FDIC reports it, because complaints usually
name the company people know (JPMORGAN CHASE & CO.), not the bank charter. A complaint name
belongs to a bank group when, after the matcher's clean-up (case, punctuation and legal suffixes
removed, the FDIC's abbreviations spelled out), it equals the holding company's name or one of its
banks' names, or when a reviewed alias links them (transform/seeds/bank_name_aliases.csv). A
cleaned-up name that fits several groups goes to the biggest only when it is ten times the next.
"""

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

import duckdb

from grumble import match

MIN_DEPOSITS_USD = 10_000_000_000  # banks with at least $10 billion of deposits
# fewer matched complaints than this usually means the complaints are filed under a name the
# match misses (a wealth manager's brokerage, say), not that the bank has almost none
MIN_COMPLAINTS = 100
TOP_BANKS = 25

# The FDIC abbreviates words in holding company names; spelled out before comparing names.
FDIC_WORDS = {
    "BCORP": "BANCORP",
    "FINL": "FINANCIAL",
    "BK": "BANK",
    "NATL": "NATIONAL",
    "CMTY": "COMMUNITY",
    "CNTY": "COUNTY",
    "ASSN": "ASSOCIATION",
    "COM": "COMMERCE",
}


def name_key(name: str, *, fdic: bool = False) -> str:
    """A name reduced for comparing: a trailing "THE" dropped ("CHARLES SCHWAB CORPORATION, THE"),
    the FDIC's abbreviations spelled out when fdic is set, then the matcher's clean-up."""
    words = re.sub(r"[^A-Za-z0-9&]+", " ", name).upper().split()
    if words[-1:] == ["THE"]:
        words = words[:-1]
    if fdic:
        words = [FDIC_WORDS.get(w, w) for w in words]
    return match.key(" ".join(words))


@dataclass
class BankGroup:
    name: str
    deposits_usd: int = 0
    keys: set[str] = field(default_factory=set)


def bank_groups(banks: list[tuple[int, str, str | None, str | None, int]]) -> dict[str, BankGroup]:
    """(fdic_cert, bank_name, holding_company, holding_company_rssd, deposits_usd) rows grouped by
    holding company; a bank with none is its own group."""
    groups: dict[str, BankGroup] = {}
    for cert, bank, holding, rssd, deposits in banks:
        gid = f"hc:{rssd}" if rssd else f"bank:{cert}"
        g = groups.setdefault(gid, BankGroup(name=holding or bank))
        g.deposits_usd += deposits
        g.keys.add(name_key(bank, fdic=True))
        if holding:
            g.keys.add(name_key(holding, fdic=True))
    return groups


def key_owners(groups: dict[str, BankGroup]) -> dict[str, str]:
    """Each cleaned-up name to the group it belongs to. A name fitting several groups goes to the
    biggest only when it has ten times the deposits of the next ("First Citizens" is one large
    bank and several small ones); otherwise it is dropped rather than guessed."""
    owners: dict[str, set[str]] = defaultdict(set)
    for gid, g in groups.items():
        for k in g.keys:
            owners[k].add(gid)
    out: dict[str, str] = {}
    for k, gids in owners.items():
        ranked = sorted(gids, key=lambda gid: -groups[gid].deposits_usd)
        if len(ranked) == 1 or (
            groups[ranked[0]].deposits_usd >= 10 * groups[ranked[1]].deposits_usd
        ):
            out[k] = ranked[0]
    return out


def banks(con: duckdb.DuckDBPyConnection) -> dict[str, Any] | None:
    """The biggest banks' complaints per $1 billion of deposits; None without FDIC data."""
    rows = con.sql(
        """
        select fdic_cert, bank_name, holding_company, holding_company_rssd, deposits_usd
        from silver.stg_bank_deposits
        """
    ).fetchall()
    months = [
        r[0]
        for r in con.sql(
            "select distinct month_start from gold.agg_company_month order by 1"
        ).fetchall()
    ]
    if not rows or len(months) < 13:
        return None
    window = months[-13:-1]  # the last 12 full months; the newest month is still arriving
    [(as_of,)] = con.sql("select max(as_of) from silver.stg_bank_deposits").fetchall()
    groups = bank_groups(rows)
    owners = key_owners(groups)
    # reviewed links for names the rules cannot match (transform/seeds/bank_name_aliases.csv)
    by_holding = {name_key(g.name, fdic=True): gid for gid, g in groups.items()}
    aliases = {
        company: by_holding[name_key(holding, fdic=True)]
        for company, holding in con.sql(
            "select company_name, holding_company from reference.bank_name_aliases"
        ).fetchall()
        if name_key(holding, fdic=True) in by_holding
    }

    complaints: dict[str, int] = defaultdict(int)
    names: dict[str, dict[str, int]] = defaultdict(dict)
    for name, n in con.execute(
        """
        select c.company_name, sum(m.complaints)::bigint
        from gold.agg_company_month m
        join gold.dim_company c using (company_key)
        where m.month_start between ? and ? and not c.is_credit_bureau
        group by 1
        """,
        [window[0], window[-1]],
    ).fetchall():
        gid = aliases.get(name) or owners.get(name_key(name))
        if gid:
            complaints[gid] += n
            names[gid][name] = n

    big = [
        (gid, g)
        for gid, g in groups.items()
        if g.deposits_usd >= MIN_DEPOSITS_USD and complaints.get(gid, 0) >= MIN_COMPLAINTS
    ]
    big.sort(key=lambda x: -x[1].deposits_usd)
    unmatched = sum(
        1
        for gid, g in groups.items()
        if g.deposits_usd >= MIN_DEPOSITS_USD and complaints.get(gid, 0) < MIN_COMPLAINTS
    )
    return {
        "deposits_as_of": as_of.isoformat(),
        "from": window[0].isoformat(),
        "to": window[-1].isoformat(),
        "min_deposits_usd": MIN_DEPOSITS_USD,
        "min_complaints": MIN_COMPLAINTS,
        "unmatched": unmatched,
        "banks": [
            {
                # the name people file complaints under, not the FDIC's abbreviated one
                "name": max(names[gid], key=lambda k: (names[gid][k], k)),
                "holding_company": g.name,
                "deposits_usd": g.deposits_usd,
                "complaints": complaints[gid],
                "per_billion": round(complaints[gid] / (g.deposits_usd / 1e9), 1),
                "complaint_names": sorted(names[gid]),
            }
            for gid, g in big[:TOP_BANKS]
        ],
    }


def states(con: duckdb.DuckDBPyConnection) -> dict[str, Any] | None:
    """Every state's complaints per 100,000 people in the newest Census year; None without it."""
    rows = con.sql(
        """
        with newest as (select max(year) as year from gold.agg_state_year)
        select a.state, a.state_name, a.year, a.population, a.complaints,
               a.complaints_not_bureaus, a.per_100k, a.per_100k_not_bureaus,
               s.tile_row, s.tile_col
        from gold.agg_state_year a
        join newest using (year)
        join reference.us_states s using (state)
        order by a.state
        """
    ).fetchall()
    if not rows:
        return None
    return {
        "year": rows[0][2],
        "states": [
            {
                "state": state,
                "name": name,
                "population": population,
                "complaints": n,
                "complaints_not_bureaus": n_not,
                "per_100k": rate,
                "per_100k_not_bureaus": rate_not,
                "row": row,
                "col": col,
            }
            for state, name, _, population, n, n_not, rate, rate_not, row, col in rows
        ],
    }


def run(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    return {"states": states(con), "banks": banks(con)}
