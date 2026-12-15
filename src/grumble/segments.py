"""Companies grouped by their complaint profile (#61).

Each company with at least 500 complaints (557 companies, 99% of all complaints) is described by
three mixes, each a set of shares that add up to 1:

- products: the share of its complaints in each product family;
- issues: the share with each issue that makes up at least 0.5% of all complaints, the rest as
  "Other issues";
- responses: how its closed complaints were closed (with an explanation, with non-monetary relief,
  with monetary relief, untimely, or otherwise).

The shares are square-rooted (so a 1% share and a 4% share differ as much as 25% and 36%: small
shares still count), and each block is scaled to the same total spread, so products, issues and
responses weigh the same however many columns each has. k-means then groups the companies.

The number of groups is the one whose grouping is most stable: for each k from 3 to 10, the
companies are resampled with replacement 20 times, k-means is refitted on each resample, and its
groups are compared with the full fit's by the adjusted Rand index (1 = the same grouping, 0 =
no better than chance). Silhouette (how much closer each company is to its own group than to the
next) is reported beside it.

Groups are described by their average mixes and their largest companies; names are given to them
by reading those descriptions (docs/segments.md), not by the code.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import polars as pl
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score

MIN_COMPLAINTS = 500
ISSUE_SHARE = 0.005  # issues kept as their own column; the rest are "Other issues"
KS = range(3, 11)
RESAMPLES = 20
SEED = 7
RESPONSES = (
    "Closed with explanation",
    "Closed with non-monetary relief",
    "Closed with monetary relief",
    "Untimely response",
)
OTHER_RESPONSE = "Closed, other"


def _mix(con: duckdb.DuckDBPyConnection, value_sql: str, where: str = "true") -> pl.DataFrame:
    """Each large company's share of complaints by `value_sql`: one row per company, one column
    per value."""
    counts = con.sql(
        f"""
        select f.company_key, {value_sql} as value, count(*) as n
        from gold.fct_complaints f join gold.dim_product p using (product_key)
        where f.company_key in (
            select company_key from gold.dim_company where complaints_all_time >= ?
        ) and {where}
        group by all
        """,  # nosec: the SQL pieces are constants in this module, not input
        params=[MIN_COMPLAINTS],
    ).pl()
    values = sorted(counts["value"].unique().to_list())
    wide = counts.pivot("value", index="company_key", values="n").fill_null(0)
    total = wide.select(pl.sum_horizontal(values)).to_series()
    return wide.select("company_key", *[(pl.col(v) / total).alias(v) for v in values])


def profiles(con: duckdb.DuckDBPyConnection) -> tuple[pl.DataFrame, dict[str, list[str]]]:
    """One row per large company: its name, complaints and the three mixes; and each block's
    columns."""
    responses = ", ".join(f"'{r}'" for r in RESPONSES)
    blocks = {
        "products": _mix(con, "p.product_family"),
        "issues": _mix(
            con,
            f"""case when f.issue in (
                    select issue from gold.fct_complaints group by issue
                    having count(*) >= {ISSUE_SHARE} * (select count(*) from gold.fct_complaints)
                ) then f.issue else 'Other issues' end""",
        ),
        "responses": _mix(
            con,
            f"""case when f.company_response in ({responses}) then f.company_response
                else '{OTHER_RESPONSE}' end""",
            "not f.is_in_progress and f.company_response is not null",
        ),
    }
    frame = con.sql(
        "select company_key, company_name, complaints_all_time as complaints"
        " from gold.dim_company where complaints_all_time >= ? order by company_key",
        params=[MIN_COMPLAINTS],
    ).pl()
    columns = {}
    for name, block in blocks.items():
        renamed = block.rename({c: f"{name}: {c}" for c in block.columns if c != "company_key"})
        columns[name] = [c for c in renamed.columns if c != "company_key"]
        frame = frame.join(renamed, on="company_key", how="left")
    every = [c for cols in columns.values() for c in cols]
    return frame.with_columns(pl.col(every).fill_null(0.0)), columns


def features(frame: pl.DataFrame, columns: dict[str, list[str]]) -> np.ndarray:
    """Square-rooted shares, each block scaled to the same total spread."""
    parts = []
    for cols in columns.values():
        block = np.sqrt(frame.select(cols).to_numpy().astype(np.float64))
        spread = float(np.sqrt(block.var(axis=0).sum())) or 1.0
        parts.append(block / spread)
    return np.hstack(parts)


def fit(x: np.ndarray, k: int, seed: int = SEED) -> np.ndarray:
    """Each company's group (0 to k-1) by k-means."""
    model = KMeans(k, n_init=20, random_state=seed).fit(x)
    return np.asarray(model.labels_, dtype=np.int64)


def stability(x: np.ndarray, ks: range = KS) -> list[dict[str, Any]]:
    """For each k: silhouette, and the adjusted Rand index between the full fit and refits on
    resampled companies (mean and lowest)."""
    rng = np.random.default_rng(SEED)
    rows = []
    for k in ks:
        if k >= len(x):
            break
        full = fit(x, k)
        agreement = []
        for _ in range(RESAMPLES):
            sample = rng.choice(len(x), len(x), replace=True)
            refit = KMeans(k, n_init=10, random_state=int(rng.integers(1 << 31))).fit(x[sample])
            agreement.append(adjusted_rand_score(full, refit.predict(x)))
        rows.append(
            {
                "k": k,
                "silhouette": round(float(silhouette_score(x, full)), 3),
                "stability_mean": round(float(np.mean(agreement)), 3),
                "stability_lowest": round(float(np.min(agreement)), 3),
                "sizes": sorted(np.bincount(full).tolist(), reverse=True),
            }
        )
    return rows


def describe(
    frame: pl.DataFrame, columns: dict[str, list[str]], labels: np.ndarray, examples: int = 8
) -> list[dict[str, Any]]:
    """Each group, largest first: its size, average mixes (top values) and largest companies."""
    groups: list[dict[str, Any]] = []
    for g in np.unique(labels):
        members = frame.filter(pl.Series(labels == g))
        profile = {}
        for name, cols in columns.items():
            avg = members.select(cols).mean().row(0)
            top = sorted(zip(cols, avg, strict=True), key=lambda kv: -kv[1])[:5]
            profile[name] = {c.split(": ", 1)[1]: round(float(v), 3) for c, v in top}
        biggest = members.sort("complaints", descending=True).head(examples)
        groups.append(
            {
                "companies": members.height,
                "complaints": int(members["complaints"].sum()),
                "profile": profile,
                "examples": [
                    {"company": n, "complaints": int(c)}
                    for n, c in biggest.select("company_name", "complaints").iter_rows()
                ],
                "_label": int(g),
            }
        )
    groups.sort(key=lambda grp: -grp["companies"])
    for i, grp in enumerate(groups, start=1):
        grp["group"] = i
    return groups


def run(con: duckdb.DuckDBPyConnection, out: Path) -> dict[str, Any]:
    """Profile, choose k, group, describe, and save the groups and each company's group."""
    frame, columns = profiles(con)
    x = features(frame, columns)
    checks = stability(x)
    best = max(checks, key=lambda row: (row["stability_mean"], row["silhouette"]))
    labels = fit(x, best["k"])
    groups = describe(frame, columns, labels)
    number = {grp.pop("_label"): grp["group"] for grp in groups}
    out.mkdir(parents=True, exist_ok=True)
    frame.select("company_key", "company_name", "complaints").with_columns(
        group=pl.Series([number[int(g)] for g in labels])
    ).write_parquet(out / "company_segments.parquet")
    result = {
        "min_complaints": MIN_COMPLAINTS,
        "companies": frame.height,
        "complaints": int(frame["complaints"].sum()),
        "k": best["k"],
        "choice": checks,
        "groups": groups,
    }
    (out / "segments.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
