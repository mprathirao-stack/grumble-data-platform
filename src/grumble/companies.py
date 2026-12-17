"""Company pages (#53): each company named in an enforcement action, with its complaints, its share
of all complaints and its timely-response rate by month, and its actions on the same timeline.

A company often appears in the complaint data under several names ("Flagstar Bank, N.A." and
"Flagstar Bank, National Association"). Names matched to the same party of an action (compared as
the matcher compares them) are taken to be one company, across actions. Names matched only to
different parties of one action stay separate: co-defendants are not the same company. A page is
named after the name with the most complaints.
"""

import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import duckdb

from grumble import match


@dataclass
class Company:
    keys: set[str] = field(default_factory=set)
    names: dict[str, str] = field(default_factory=dict)  # company_key -> complaint name
    actions: set[str] = field(default_factory=set)


def group(matches: list[tuple[str, str, str, str]]) -> list[Company]:
    """(action_id, party, company_key, company_name) rows grouped into companies: two names are one
    company when they were matched to the same party, directly or through a chain (union-find)."""
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for _, party, key, _ in matches:
        parent[find(f"name:{key}")] = find(f"party:{match.key(party)}")

    companies: dict[str, Company] = {}
    for action_id, _, key, name in matches:
        c = companies.setdefault(find(f"name:{key}"), Company())
        c.keys.add(key)
        c.names[key] = name
        c.actions.add(action_id)
    return list(companies.values())


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:80] or "company"


def several_parties(title: str) -> bool:
    """Whether an action names more than one company or person, so its amounts may be shared."""
    return "et al" in title.lower() or len({match.key(p) for p in match.parties(title)}) > 1


def build(con: duckdb.DuckDBPyConnection) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """The list of companies and one record per company, keyed by slug."""
    matches = con.sql(
        """
        select distinct m.action_id, m.party, b.company_key, b.company_name
        from reference.enforcement_company_matches as m
        join gold.bridge_enforcement_companies as b
          on b.action_id = m.action_id and b.company_name = m.company_name
        where m.decision = 'accept'
        """
    ).fetchall()
    monthly: dict[str, list[tuple[date, int, int, int]]] = {}
    for key, month, n, responded, timely in con.sql(
        """
        select company_key, month_start, complaints, with_response, timely
        from gold.agg_company_month
        where company_key in (select company_key from gold.bridge_enforcement_companies)
        order by month_start
        """
    ).fetchall():
        monthly.setdefault(key, []).append((month, n, responded, timely))
    totals = dict(
        con.sql(
            "select month_start, sum(complaints)::bigint from gold.agg_company_month group by 1"
        ).fetchall()
    )
    if not totals:
        return [], {}
    newest = max(totals)  # the newest month is still arriving, so it is left out
    actions = {
        r[0]: r
        for r in con.sql(
            """
            select action_id, action_title, filed_on, url, civil_penalty_usd, redress_usd,
                   is_closed, status
            from gold.fct_enforcement_actions
            """
        ).fetchall()
    }

    listing: list[dict[str, Any]] = []
    pages: dict[str, dict[str, Any]] = {}
    for c in group(matches):
        by_month: dict[date, list[int]] = {}
        complaints_by_key: dict[str, int] = {}
        for key in c.keys:
            for month, n, responded, timely in monthly.get(key, []):
                if month >= newest:
                    continue
                row = by_month.setdefault(month, [0, 0, 0])
                row[0] += n
                row[1] += responded
                row[2] += timely
                complaints_by_key[key] = complaints_by_key.get(key, 0) + n
        name = c.names[max(c.keys, key=lambda k: (complaints_by_key.get(k, 0), c.names[k]))]
        slug = slugify(name)
        while slug in pages:
            slug += "-2"
        filed = sorted(
            (actions[a] for a in c.actions if a in actions), key=lambda r: (r[2] or date.min, r[0])
        )
        record = {
            "slug": slug,
            "name": name,
            "other_names": sorted(n for n in c.names.values() if n != name),
            "complaints": sum(complaints_by_key.values()),
            "months": [
                {
                    "month": m.isoformat(),
                    "complaints": n,
                    "share": round(n / totals[m], 6) if totals.get(m) else 0,
                    "timely": round(t / r, 4) if r else None,
                }
                for m, (n, r, t) in sorted(by_month.items())
            ],
            "actions": [
                {
                    "id": a,
                    "title": title,
                    "filed_on": filed_on.isoformat() if filed_on else None,
                    "url": url,
                    "civil_penalty_usd": penalty,
                    "redress_usd": redress,
                    "closed": bool(closed),
                    "status": status,
                    # the amounts are the whole action's, and may be another party's to pay
                    "several_parties": several_parties(title),
                }
                for a, title, filed_on, url, penalty, redress, closed, status in filed
            ],
        }
        pages[slug] = record
        listing.append(
            {
                "slug": slug,
                "name": name,
                "complaints": record["complaints"],
                "actions": len(record["actions"]),
                "last_action": max((x["filed_on"] or "" for x in record["actions"]), default=None),
            }
        )
    listing.sort(key=lambda c: (-c["complaints"], c["name"]))
    return listing, pages


def first_incomplete_month(con: duckdb.DuckDBPyConnection) -> str:
    """The first day of the newest complaint's month: facts for summaries stop before it."""
    [(newest,)] = con.sql("select max(date_received) from gold.fct_complaints").fetchall()
    return newest.replace(day=1).isoformat()


def publish(
    con: duckdb.DuckDBPyConnection, out_dir: Path, summaries_dir: Path | None = None
) -> list[Path]:
    """Write companies/index.json and companies/<slug>.json, each page with its written summary
    when one matches its facts (#78); returns the paths."""
    from grumble import summaries

    folder = out_dir / "companies"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.json"):
        old.unlink()  # a company that no longer has a match loses its page
    listing, pages = build(con)
    if summaries_dir is not None:
        summaries.attach(pages, first_incomplete_month(con), summaries_dir)
    else:
        for page in pages.values():
            page["summary"] = None
    written = []
    index = folder / "index.json"
    index.write_text(json.dumps({"companies": listing}, indent=1) + "\n")
    written.append(index)
    for slug, record in pages.items():
        path = folder / f"{slug}.json"
        path.write_text(json.dumps(record, separators=(",", ":")) + "\n")
        written.append(path)
    return written
