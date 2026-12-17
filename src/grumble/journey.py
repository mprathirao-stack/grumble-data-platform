"""From the CFPB's file to this site's numbers, shown on real complaints (the Data page).

Writes journey.json: a few complaints as the CFPB published them, the same complaints after
cleaning, the published monthly number each is counted in, and how each changed between copies;
then the same steps for the whole file, the three harder
transformations (history, matching names, reading amounts) and one record from each other source.

Nothing is made up or recomputed here: the raw values come from the lake (bronze keeps every value
as text), the cleaned ones from the warehouse. Each example is the first complaint that fits a
rule in `EXAMPLES`, so the choice doesn't depend on who it is about.
"""

import csv
import io
import json
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import duckdb

from grumble import match, paths
from grumble.ingest import bronze

FILE = "journey.json"

# The file's columns in its own order: the CFPB's heading, the cleaned columns it becomes, and the
# rule. A test checks that the headings are the ones the load expects and that every cleaned column
# is listed.
FIELDS: list[tuple[str, list[str], str]] = [
    ("Date received", ["date_received"], "Text becomes a real date, so days can be counted."),
    ("Product", ["product"], "Kept as published. A reviewed list adds a stable product group."),
    ("Sub-product", ["sub_product"], "Kept as published. An empty cell is marked as missing."),
    ("Issue", ["issue"], "Kept as published."),
    ("Sub-issue", ["sub_issue"], "Kept as published. An empty cell is marked as missing."),
    (
        "Company public response",
        ["company_public_response"],
        "Kept as published. An empty cell is marked as missing.",
    ),
    ("Company", ["company"], "Kept as published. A list of the three credit bureaus flags them."),
    ("State", ["state"], "Kept as published. An empty cell is marked as missing."),
    (
        "ZIP code",
        ["zip5", "zip3"],
        "Split in two: the full code when there is one, and its first three digits. The CFPB hides"
        " the last two digits in areas with few people.",
    ),
    (
        "Tags",
        ["is_older_american", "is_servicemember"],
        "One list in a single cell becomes a yes or no for each tag.",
    ),
    ("Submitted via", ["submitted_via"], "Kept as published."),
    (
        "Date sent to company",
        ["date_sent_to_company", "days_to_company"],
        "Text becomes a real date, and the days since the complaint came in are worked out.",
    ),
    (
        "Company response to consumer",
        ["company_response", "is_in_progress", "is_closed_with_relief"],
        "Kept as published, plus two yes or no answers that the charts count.",
    ),
    ("Timely response?", ["is_timely"], "The word Yes or No becomes true or false."),
    ("Complaint ID", ["complaint_id"], "Text becomes a number. No two rows may share one."),
]

# key, title, what it shows, and the query that gives its complaint_id
EXAMPLES: list[tuple[str, str, str, str]] = [
    (
        "changed",
        "An answer that changed",
        "The company's answer changed at least twice between saved copies of the file. The CFPB's"
        " own file shows only the latest answer.",
        """
        select complaint_id from gold.dim_complaint_history
        group by complaint_id
        having count(distinct company_response) >= 3 and not bool_or(is_removed)
        order by complaint_id limit 1
        """,
    ),
    (
        "tags",
        "Two facts in one cell",
        "The file puts two tags in a single cell and leaves the sub-issue cell empty.",
        """
        select complaint_id from silver.stg_complaints
        where is_older_american and is_servicemember and sub_issue is null and zip3 is not null
        order by complaint_id limit 1
        """,
    ),
    (
        "renamed",
        "A product with an old name",
        "The CFPB has renamed its products over the years. Grouping the names lets one chart cover"
        " every year since 2011.",
        """
        select f.complaint_id from gold.fct_complaints f join gold.dim_product p using (product_key)
        where p.product <> p.product_family and p.taxonomy_era like '%-2017'
        order by f.complaint_id limit 1
        """,
    ),
    (
        "zip",
        "A shortened ZIP code",
        "Few people live in this area, so the CFPB hides the end of the ZIP code.",
        """
        select complaint_id from silver.stg_complaints
        where zip5 is null and zip3 is not null and date_received >= date '2024-01-01'
        order by complaint_id limit 1
        """,
    ),
    (
        "removed",
        "A complaint that was removed",
        "It was in an earlier file and is gone from the newest one. Grumble stops counting it but"
        " keeps its history.",
        """
        select complaint_id from gold.dim_complaint_history
        where is_removed order by last_seen desc, complaint_id desc limit 1
        """,
    ),
]


def _rows(con: duckdb.DuckDBPyConnection, sql: str, params: Any = None) -> list[dict[str, Any]]:
    cursor = con.execute(sql, params)
    names = [d[0] for d in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def raw_rows(
    con: duckdb.DuckDBPyConnection, data_dir: Path, ids: list[int]
) -> dict[int, dict[str, Any]]:
    """Each complaint as the newest saved copy that has it published it: every value as text."""
    files = [str(c.path) for c in bronze.copies(data_dir / paths.BRONZE.name)]
    # the same-day copy, which the warehouse reads when the lake has no copy that day
    files += [str(p) for p in sorted((data_dir / "check").glob("complaints/*/complaints.parquet"))]
    if not files or not ids:
        return {}
    has_change = "_change" in {
        r[0] for r in con.execute(f"describe select * from {bronze.READ_MANY}", [files]).fetchall()
    }
    columns = ", ".join(bronze.EXPECTED_COLUMNS)
    found = _rows(
        con,
        f"""
        select {columns}, _snapshot_date::varchar as copy
        from {bronze.READ_MANY}
        where complaint_id in (select unnest(?)::varchar)
          {"and _change is distinct from 'removed'" if has_change else ""}
        qualify row_number() over (partition by complaint_id order by _snapshot_date desc) = 1
        """,  # nosec: our own column names; files and ids are parameters
        [files, ids],
    )
    return {int(row["complaint_id"]): row for row in found}


def csv_line(values: list[str | None]) -> str:
    """The values as one line of the CFPB's file: quotes only where a value needs them."""
    out = io.StringIO()
    csv.writer(out, lineterminator="").writerow(["" if v is None else v for v in values])
    return out.getvalue()


def counted(con: duckdb.DuckDBPyConnection, complaint_id: int) -> dict[str, Any] | None:
    """The row of the monthly table that counts this complaint, or None when none does."""
    found = _rows(
        con,
        """
        select p.product_family, p.taxonomy_era, co.company_name, co.is_credit_bureau,
               m.month_start::varchar as month, m.complaints::bigint as complaints,
               m.timely::bigint as timely, m.closed_with_relief::bigint as closed_with_relief
        from gold.fct_complaints f
        join gold.dim_product p using (product_key)
        join gold.dim_company co using (company_key)
        join gold.agg_monthly_by_family m
          on m.month_start = date_trunc('month', f.date_received)
         and m.product_family = p.product_family and m.is_credit_bureau = co.is_credit_bureau
        where f.complaint_id = ?
        """,
        [complaint_id],
    )
    return found[0] if found else None


def examples(con: duckdb.DuckDBPyConnection, data_dir: Path) -> list[dict[str, Any]]:
    ids: dict[str, int] = {}
    for key, _, _, sql in EXAMPLES:
        if found := con.execute(sql).fetchall():
            ids[key] = found[0][0]
    raw = raw_rows(con, data_dir, list(ids.values()))
    cleaned = {
        row["complaint_id"]: row
        for row in _rows(
            con,
            "select * exclude (snapshot_date) from silver.stg_complaints"
            " where complaint_id in (select unnest(?))",
            [list(ids.values())],
        )
    }
    found = []
    for key, title, why, _ in EXAMPLES:
        complaint_id = ids.get(key)
        if complaint_id is None or complaint_id not in raw:
            continue
        published = raw[complaint_id]
        values = [published[c] for c in bronze.EXPECTED_COLUMNS]
        row = cleaned.get(complaint_id)
        history = _rows(
            con,
            """
            select valid_from::varchar as seen_from, valid_to::varchar as seen_until,
                   company_response, is_timely, product, last_seen::varchar as last_seen,
                   is_removed
            from gold.dim_complaint_history where complaint_id = ? order by version
            """,
            [complaint_id],
        )
        found.append(
            {
                "key": key,
                "title": title,
                "why": why,
                "complaint_id": complaint_id,
                "copy": published["copy"],
                "line": csv_line(values),
                "raw": values,
                # in the order of `fields`; null when the newest file no longer has the complaint
                "cleaned": None
                if row is None
                else [
                    [
                        {
                            "column": c,
                            "value": None
                            if row[c] is None
                            else str(row[c]).lower()
                            if isinstance(row[c], bool)
                            else str(row[c]),
                        }
                        for c in columns
                    ]
                    for _, columns, _ in FIELDS
                ],
                "counted": counted(con, complaint_id),
                "history": [
                    {k: h[k] for k in ("seen_from", "company_response", "is_timely", "product")}
                    for h in history
                ],
                "last_seen": history[-1]["last_seen"] if history else published["copy"],
                "removed": bool(history and history[-1]["is_removed"]),
            }
        )
    return found


def totals(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """The same steps for the whole file: rows at each stage, and how often each rule applied."""
    [row] = _rows(
        con,
        """
        select count(*) as complaints,
               count(*) filter (where zip5 is null and zip3 is not null) as short_zip,
               count(*) filter (where zip3 is null) as no_zip,
               count(*) filter (where is_older_american or is_servicemember) as tagged,
               count(*) filter (where sub_issue is null) as no_sub_issue,
               min(snapshot_date)::varchar as copy
        from silver.stg_complaints
        """,
    )
    [more] = _rows(
        con,
        """
        select (select count(*) from silver.stg_copies) as copies,
               (select count(*) from gold.dim_complaint_history) as versions,
               (select count(*) from gold.dim_company) as companies,
               (select count(*) from gold.dim_product) as product_names,
               (select count(distinct product_family) from gold.dim_product) as product_groups,
               (select count(*) from gold.agg_monthly_by_family) as monthly_rows
        """,
    )
    return row | more


# one record from each other source: its raw values, and what they become
SOURCES: list[dict[str, Any]] = [
    {
        "name": "CFPB search service (API)",
        "what": "The same complaints, one record at a time, with the time each arrived.",
        "use": "Checking the main file, and the chart of when complaints arrive",
        "table": "silver.stg_api_complaints",
        "sql": """
            select strftime(r.date_received::timestamptz at time zone 'UTC', '%Y-%m-%dT%H:%M:%SZ')
                       as "date_received",
                   r.timely as "timely",
                   strftime(s.received_at_eastern, '%Y-%m-%d %H:%M') || ' Eastern time'
                       as "→ received_at_eastern",
                   s.is_timely::varchar as "→ is_timely"
            from silver.stg_api_complaints s
            join bronze_api.complaints r using (complaint_id)
            order by complaint_id limit 1
        """,
    },
    {
        "name": "CFPB enforcement pages",
        "what": "Web pages about the actions the CFPB took, written for people to read.",
        "use": "Company pages, and the study of complaints before an action",
        "table": "silver.stg_enforcement_actions",
        "sql": """
            select sentence as "Sentence on the page", kind as "→ kind", usd::varchar as "→ usd"
            from silver.stg_enforcement_amounts
            where kind = 'civil_penalty' and not is_corrected and length(sentence) < 220
            order by length(sentence), action_id limit 1
        """,
    },
    {
        "name": "FDIC list of banks",
        "what": "Every insured bank with its deposits, in thousands of dollars.",
        "use": "Complaints per $1 billion of deposits",
        "table": "silver.stg_bank_deposits",
        "sql": """
            select r.NAME as "NAME", r.DEP::varchar as "DEP", r.REPDTE as "REPDTE",
                   s.deposits_usd::varchar as "→ deposits_usd", s.as_of::varchar as "→ as_of"
            from silver.stg_bank_deposits s join bronze_fdic.institutions r on r.CERT = s.fdic_cert
            order by s.deposits_usd desc, s.fdic_cert limit 1
        """,
    },
    {
        "name": "Census Bureau population",
        "what": "People in each state by year. States have number codes in place of letters.",
        "use": "Complaints per 100,000 people",
        "table": "silver.stg_state_population",
        "sql": """
            select r.state_fips as "STATE", r.state_name as "NAME",
                   r.population::varchar as "POPESTIMATE (a column per year)",
                   s.state as "→ state", s.year::varchar as "→ year",
                   s.population::varchar as "→ population"
            from silver.stg_state_population s
            join bronze_census.state_population r
              on r.state_name = s.state_name and r.year = s.year
            order by s.year desc, r.state_fips limit 1
        """,
    },
]


def sources(con: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    """The other sources that have been loaded, each with one record before and after."""
    found = []
    for source in SOURCES:
        rows = con.execute(f"select count(*) from {source['table']}").fetchall()[0][0]  # nosec
        if not rows:
            continue
        record = next(iter(_rows(con, source["sql"])), {})
        cells = [{"name": k.removeprefix("→ "), "value": v} for k, v in record.items()]
        split = sum(not k.startswith("→ ") for k in record)
        found.append(
            {
                **{k: source[k] for k in ("name", "what", "use")},
                "rows": rows,
                "before": cells[:split],
                "after": cells[split:],
            }
        )
    return found


def history(con: duckdb.DuckDBPyConnection, data_dir: Path) -> dict[str, Any] | None:
    """One complaint in every saved copy of the file, and the versions built by comparing them."""
    copies = _rows(
        con,
        "select snapshot_date::varchar as copy, complaints, added, changed, removed"
        " from silver.stg_copies order by snapshot_date",
    )
    found = con.execute(EXAMPLES[0][3]).fetchall()
    files = [str(c.path) for c in bronze.copies(data_dir / paths.BRONZE.name)]
    if len(copies) < 2 or not found or not files:
        return None
    complaint_id = found[0][0]
    stored = {
        row["copy"]: row["response"]
        for row in _rows(
            con,
            f"""
            select _snapshot_date::varchar as copy, company_response_to_consumer as response
            from {bronze.READ_MANY} where complaint_id = ?::varchar
            """,  # nosec: our own constant; files and the id are parameters
            [files, complaint_id],
        )
    }
    # a later copy is stored as its changes, so a copy without a row says what the last one said
    said: str | None = None
    in_copies = []
    for c in copies:
        said = stored.get(c["copy"], said)
        in_copies.append({"copy": c["copy"], "response": said})
    return {
        "complaint_id": complaint_id,
        "in_copies": in_copies,
        "versions": _rows(
            con,
            """
            select valid_from::varchar as seen_from, valid_to::varchar as replaced_in,
                   company_response as response
            from gold.dim_complaint_history where complaint_id = ? order by version
            """,
            [complaint_id],
        ),
        "rows_compared": sum(c["complaints"] for c in copies),
        "changed": sum(c["changed"] for c in copies),
        "removed": sum(c["removed"] for c in copies),
        "versions_total": con.execute("select count(*) from gold.dim_complaint_history").fetchall()[
            0
        ][0],
    }


def matching(con: duckdb.DuckDBPyConnection) -> dict[str, Any] | None:
    """Company names from legal actions against the names in complaints: three telling decisions.

    Shown are the same name written least alike, the accepted match that looks least alike and the
    rejected one that looks most alike.
    """
    if not con.execute("select count(*) from silver.stg_enforcement_actions").fetchall()[0][0]:
        return None
    rows = _rows(
        con,
        """
        select m.action_id, a.action_title as action, m.party, m.company_name as company,
               m.method, m.decision, m.note
        from reference.enforcement_company_matches m
        join gold.fct_enforcement_actions a using (action_id)
        order by a.filed_on desc, m.action_id, m.party, m.company_name
        """,
    )

    def alike(row: dict[str, Any]) -> float:
        if row["method"] == "exact":
            return SequenceMatcher(None, row["party"].lower(), row["company"].lower()).ratio()
        return SequenceMatcher(None, match.key(row["party"]), match.key(row["company"])).ratio()

    same = [r for r in rows if r["method"] == "exact" and r["decision"] == "accept"]
    accepted = [r for r in rows if r["method"] != "exact" and r["decision"] == "accept"]
    rejected = [r for r in rows if r["decision"] == "reject"]
    if not (same and accepted and rejected):
        return None
    close = [r for r in rejected if r["method"] != "exact"] or rejected
    shown = [
        ("same", min(same, key=alike)),
        ("accepted", min(accepted, key=alike)),
        ("rejected", max(close, key=alike)),
    ]
    return {
        "pairs": [
            {
                "outcome": outcome,
                **{k: r[k] for k in ("action", "party", "company", "note")},
                "party_key": match.key(r["party"]),
                "company_key": match.key(r["company"]),
            }
            for outcome, r in shown
        ],
        "same": len(same),
        "accepted": len(accepted),
        "rejected": len(rejected),
        "actions": con.execute("select count(*) from gold.fct_enforcement_actions").fetchall()[0][
            0
        ],
        "linked": len({r["action_id"] for r in same + accepted}),
    }


def amounts(con: duckdb.DuckDBPyConnection) -> dict[str, Any] | None:
    """Money read out of a legal summary: the shortest sentence with a paid and a waived amount."""
    found = _rows(
        con,
        """
        select action_id, sentence from silver.stg_enforcement_amounts
        where not is_corrected
        group by action_id, sentence
        having bool_or(is_suspended) and bool_or(not is_suspended)
           and count(*) = 2 and bool_and(kind in ('civil_penalty', 'redress'))
        order by length(sentence), action_id limit 1
        """,
    )
    if not found:
        return None
    [example] = found
    [action] = _rows(
        con,
        "select action_title as action, url from gold.fct_enforcement_actions where action_id = ?",
        [example["action_id"]],
    )
    [totals_row] = _rows(
        con,
        """
        select count(*) as found, count(distinct action_id) as actions,
               count(*) filter (where kind = 'civil_penalty') as penalties,
               count(*) filter (where kind = 'redress') as redress,
               count(*) filter (where is_suspended) as suspended
        from silver.stg_enforcement_amounts
        """,
    )
    return {
        **action,
        "sentence": example["sentence"],
        "read": _rows(
            con,
            """
            select kind, usd::bigint as usd, is_suspended as suspended
            from silver.stg_enforcement_amounts
            where action_id = ? and sentence = ? order by amount_number
            """,
            [example["action_id"], example["sentence"]],
        ),
        **totals_row,
    }


def build(con: duckdb.DuckDBPyConnection, data_dir: Path) -> dict[str, Any]:
    return {
        "fields": [{"name": n, "columns": c, "rule": r} for n, c, r in FIELDS],
        "examples": examples(con, data_dir),
        "totals": totals(con),
        "harder": {
            "history": history(con, data_dir),
            "matching": matching(con),
            "amounts": amounts(con),
        },
        "sources": sources(con),
    }


def publish(con: duckdb.DuckDBPyConnection, data_dir: Path, out_dir: Path) -> Path:
    target = out_dir / FILE
    target.write_text(json.dumps(build(con, data_dir), indent=1, ensure_ascii=False) + "\n")
    return target
