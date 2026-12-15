"""Company groups by complaint profile (#61), on a small synthetic warehouse."""

from pathlib import Path

import duckdb
import numpy as np
import pytest

from grumble import segments

# three kinds of company: (product family, issue, response), each with some noise
KINDS = {
    "Servicing": ("Mortgage", "Trouble during payment process", "Closed with explanation"),
    "Collections": ("Debt collection", "Attempts to collect debt not owed", "Untimely response"),
    "Bank": ("Bank accounts", "Managing an account", "Closed with monetary relief"),
}


def warehouse() -> duckdb.DuckDBPyConnection:
    rng = np.random.default_rng(11)
    con = duckdb.connect()
    con.execute("create schema gold")
    con.execute("create table gold.dim_product (product_key varchar, product_family varchar)")
    families = sorted({k[0] for k in KINDS.values()})
    con.executemany("insert into gold.dim_product values (?, ?)", [(f, f) for f in families])
    con.execute(
        "create table gold.dim_company"
        " (company_key varchar, company_name varchar, complaints_all_time bigint)"
    )
    con.execute(
        "create table gold.fct_complaints (company_key varchar, product_key varchar,"
        " issue varchar, company_response varchar, is_in_progress boolean)"
    )
    issues = [k[1] for k in KINDS.values()]
    responses = [k[2] for k in KINDS.values()]
    rows: list[tuple[str, str, str, str | None, bool]] = []
    for kind, (family, issue, response) in KINDS.items():
        for i in range(8):
            key = f"{kind.lower()}-{i}"
            n = 100 + 20 * i
            con.execute("insert into gold.dim_company values (?, ?, ?)", [key, f"{kind} {i}", n])
            for _ in range(n):
                noisy = rng.random() < 0.15
                rows.append(
                    (
                        key,
                        family if not noisy else families[rng.integers(3)],
                        issue if not noisy else issues[rng.integers(3)],
                        response if not noisy else responses[rng.integers(3)],
                        rng.random() < 0.05,
                    )
                )
    # a small company below the threshold is left out
    con.execute("insert into gold.dim_company values ('tiny', 'Tiny Co', 3)")
    rows += [("tiny", "Mortgage", "Trouble during payment process", None, False)] * 3
    con.executemany("insert into gold.fct_complaints values (?, ?, ?, ?, ?)", rows)
    return con


@pytest.fixture
def small(monkeypatch):
    monkeypatch.setattr(segments, "MIN_COMPLAINTS", 50)
    monkeypatch.setattr(segments, "KS", range(2, 7))
    return warehouse()


def test_each_block_is_a_set_of_shares(small):
    frame, columns = segments.profiles(small)
    assert frame.height == 24  # the tiny company is left out
    for cols in columns.values():
        totals = frame.select(cols).sum_horizontal().to_numpy()
        assert np.allclose(totals, 1.0)
    assert "responses: Closed, other" not in columns["responses"]  # every response here is named
    x = segments.features(frame, columns)
    assert x.shape == (24, sum(len(c) for c in columns.values()))


def test_the_three_kinds_are_found_and_named_by_their_largest_companies(small, tmp_path: Path):
    result = segments.run(small, tmp_path)
    assert result["k"] == 3
    chosen = next(row for row in result["choice"] if row["k"] == 3)
    assert chosen["stability_mean"] > 0.9
    groups = result["groups"]
    assert sorted(g["companies"] for g in groups) == [8, 8, 8]
    for group in groups:
        kinds = {e["company"].split()[0] for e in group["examples"]}
        assert len(kinds) == 1  # every company in a group is of one kind
        top_family = next(iter(group["profile"]["products"]))
        assert top_family == KINDS[kinds.pop()][0]
    assert (tmp_path / "company_segments.parquet").exists()
    assert (tmp_path / "segments.json").exists()
