"""Company-name linking (#42), on a small synthetic warehouse."""

from pathlib import Path

import duckdb
import numpy as np
import polars as pl

from grumble import company_links as cl

STATES = ["CA", "TX", "WA", "IL", "OR", "MO", "NY", "FL", "GA", "OH"]
FAMILIES = ["Mortgage", "Debt collection", "Credit cards"]
FILLER = [
    "alpha",
    "bravo",
    "charlie",
    "delta",
    "echo",
    "foxtrot",
    "golf",
    "hotel",
    "india",
    "juliet",
    "kilo",
    "lima",
    "mike",
    "november",
    "oscar",
    "papa",
    "quebec",
    "romeo",
    "sierra",
    "tango",
]
# name, home state, product family, complaints
COMPANIES = [
    ("Ada Lending, Inc.", "CA", "Mortgage", 60),
    ("ADA LENDING INC", "CA", "Mortgage", 20),  # the same apart from case and punctuation
    ("Rex Servicing LLC", "TX", "Debt collection", 40),
    ("Rex Servicing, Inc.", "TX", "Debt collection", 30),  # the same, a new legal form
    ("Bolt Collections, Inc.", "WA", "Debt collection", 40),
    ("Bolt Collections LLC", "IL", "Credit cards", 30),  # a different firm, elsewhere
    ("Cora Credit, Inc. (OR)", "OR", "Debt collection", 30),
    ("Cora Credit, Inc. (MO)", "MO", "Debt collection", 30),  # the CFPB's qualifiers differ
    ("Dune Mortgage", "NY", "Mortgage", 30),
    ("Dune Mortgages Group", "NY", "Mortgage", 30),  # similar, not the same name
    *[(f"Filler {w} Company", STATES[i % 10], FAMILIES[i % 3], 10) for i, w in enumerate(FILLER)],
]


def warehouse() -> duckdb.DuckDBPyConnection:
    rng = np.random.default_rng(5)
    con = duckdb.connect()
    con.execute("create schema gold")
    con.execute("create table gold.dim_product (product_key varchar, product_family varchar)")
    con.executemany("insert into gold.dim_product values (?, ?)", [(f, f) for f in FAMILIES])
    con.execute(
        "create table gold.dim_company"
        " (company_key varchar, company_name varchar, complaints_all_time bigint)"
    )
    con.execute(
        "create table gold.fct_complaints (company_key varchar, state varchar, product_key varchar)"
    )
    rows = []
    for i, (name, home, family, n) in enumerate(COMPANIES):
        con.execute("insert into gold.dim_company values (?, ?, ?)", [f"c{i:02d}", name, n])
        for _ in range(n):  # 80% from the home state, the rest anywhere
            state = home if rng.random() < 0.8 else STATES[rng.integers(len(STATES))]
            rows.append((f"c{i:02d}", state, family))
    con.executemany("insert into gold.fct_complaints values (?, ?, ?)", rows)
    return con


def labels() -> pl.DataFrame:
    def pair(n: int, a: int, b: int, decision: str) -> dict:
        return {
            "pair": n,
            "unique_id_l": f"c{a:02d}",
            "unique_id_r": f"c{b:02d}",
            "decision": decision,
        }

    return pl.DataFrame(
        [
            pair(1, 0, 1, "same"),
            pair(2, 2, 3, "same"),
            pair(3, 4, 5, "different"),
            pair(4, 6, 7, "different"),
            pair(5, 8, 9, "different"),
        ]
    )


def test_names_are_cleaned_and_their_qualifiers_kept_apart():
    assert cl.clean("CHARLES SCHWAB CORPORATION, THE") == "charles schwab"
    assert cl.clean("Credit Associates, Inc. (OR)") == "credit associates"
    assert cl.qualifier("Credit Associates, Inc. (OR)") == "or"
    assert cl.qualifier("Accounts Receivable Management, Inc (Closed)") is None
    assert cl.qualifier("Ada Lending") is None


def test_the_same_company_is_linked_and_different_ones_are_not(tmp_path: Path):
    frame = cl.companies(warehouse())
    assert frame.height == len(COMPANIES)
    shares = frame.filter(pl.col("name") == "Ada Lending, Inc.")["state_mix"].to_list()[0]
    assert abs(sum(shares) - 1) < 1e-9

    total = frame.height * (frame.height - 1) // 2
    model = cl.train(frame, labels(), total)
    pairs, groups = cl.link(frame, model)
    linked = {
        frozenset((a, b))
        for a, b, p in pairs.select("name_l", "name_r", "match_probability").iter_rows()
        if p >= cl.LINK_ABOVE
    }
    assert frozenset(("Ada Lending, Inc.", "ADA LENDING INC")) in linked
    assert frozenset(("Rex Servicing LLC", "Rex Servicing, Inc.")) in linked
    assert frozenset(("Cora Credit, Inc. (OR)", "Cora Credit, Inc. (MO)")) not in linked
    assert frozenset(("Dune Mortgage", "Dune Mortgages Group")) not in linked
    assert not any("Filler" in name for pair in linked for name in pair)

    ada = groups.filter(pl.col("name").str.to_lowercase().str.starts_with("ada"))
    assert ada["cluster_id"].n_unique() == 1
    assert cl.confusion(pairs, labels())["false_links"] == 0

    summary = cl.write(pairs, groups, tmp_path)
    assert summary["links"] == len(linked)
    assert summary["names_in_those_groups"] == 2 * summary["groups_of_two_or_more"]
    assert (tmp_path / "company_links.parquet").exists()
