"""Themes in the enforcement actions (#63).

Every enforcement action has a summary on the CFPB's site. The summaries describe what the company
did, but also the procedure (a lawsuit, a consent order, a judgment), the law broken and the money
ordered, and their style changed over the years: up to about 2017 they read like press releases
("The CFPB took action against ..."). Each summary is first reduced to its conduct:

- only sentences that say what was found or alleged are kept (at most four), or the whole summary
  when none do; sentences about ending an order are dropped;
- the company's own name, amounts, numbers, the names of laws and rules, and stock phrases
  ("the Bureau found that", "in violation of") are removed.

Grouping these texts without guidance (k-means on their embeddings, as for the company groups)
still split them partly by style and era, and no grouping was stable (`unguided` below). So the
themes are a codebook instead: twelve kinds of conduct, each described in a sentence. Each
action is embedded with the same small open model as the order search (bge-small-en-v1.5) and
given the theme whose description is most similar, and the next most similar as a second theme,
since many actions involve two. The CFPB's own product tags, which the assignment never sees,
check it where a tag names a kind of conduct (Fair Lending, Debt Relief, Remittances).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
from sklearn.decomposition import PCA

from grumble import segments, stats

DIRECTIONS = 5
KS = range(4, 13)
SEED = 7
MAX_SENTENCES = 4

NOT_DESCRIBED = "Conduct not described"

CODEBOOK = {
    "Deceptive advertising and marketing": "Advertising or marketing that misled consumers:"
    " misstating the annual percentage rate or the cost of loans, false claims in mailers,"
    " implying government approval, or deceptive marketing of add-on products and credit scores.",
    "Illegal fees and charges": "Charging consumers fees, interest or premiums they did not owe or"
    " agree to: unauthorized charges, add-on products they never received, force-placed"
    " insurance, or interest above legal limits.",
    "Debt collection abuse": "Collecting or trying to collect debts by threatening prosecution or"
    " lawsuits, harassing people, collecting money they did not owe or loans that were void,"
    " suing with false court documents, or selling debts with wrong balances.",
    "Debt relief and credit repair scams": "Companies selling debt relief, debt settlement, credit"
    " repair or foreclosure rescue services that charged upfront fees before doing the work"
    " and falsely promised to cut consumers' debts or fix their credit.",
    "Mortgage servicing and foreclosure": "Mortgage servicers mishandling payments, forbearance,"
    " loss mitigation and loan modification applications, or foreclosing while borrowers sought"
    " help.",
    "Credit reporting errors": "Furnishing inaccurate information to credit reporting agencies,"
    " mishandling credit report disputes, or improperly obtaining or selling consumer reports.",
    "Lending discrimination": "Discrimination in lending on race, national origin or sex:"
    " redlining, discriminatory pricing or denying credit, under fair lending laws.",
    "Kickbacks and referral fees": "Illegal kickbacks or payments for referrals of mortgage or"
    " settlement business, fee splitting or marketing-services agreements.",
    "Servicemember protections": "Violating protections for active-duty servicemembers and their"
    " families, such as the Military Lending Act cap on interest or other military rules.",
    "Payments, transfers and account errors": "Errors with bank accounts, prepaid cards,"
    " remittances or electronic fund transfers: unauthorized debits, failing to resolve errors,"
    " missing disclosures.",
    "Student loans": "Student loan servicing or lending, including by for-profit colleges:"
    " misallocating payments, misleading borrowers about repayment options, or collecting on"
    " private student loans.",
    "Data reporting and record keeping": "Inaccurate mortgage data reporting under HMDA, poor"
    " compliance management, or failing to keep required records.",
    # not a kind of conduct: a summary that names only the outcome lands here instead of being
    # forced into the theme it happens to be nearest
    NOT_DESCRIBED: "The company was ordered to pay a penalty and stop its illegal practices; the"
    " order was ended or the case dismissed.",
}

# CFPB product tags that name a kind of conduct, and the theme each should mostly land in
TAG_CHECKS = {
    "Fair Lending": "Lending discrimination",
    "Debt Relief": "Debt relief and credit repair scams",
    "Remittances": "Payments, transfers and account errors",
    "Mortgage Servicing": "Mortgage servicing and foreclosure",
    "Debt Collection": "Debt collection abuse",
    "Furnishing": "Credit reporting errors",
    "Student Loan Servicing": "Student loans",
}

Embed = Callable[[list[str]], list[list[float]]]  # texts to vectors

CONDUCT = re.compile(
    r"\b(found|alleg\w*|violat\w*|deceptive|unfair|abusive|failed|failing|illegal\w*)\b", re.I
)
SENTENCE = re.compile(r"(?<=[.;])\s+(?=[A-Z])")
BOILERPLATE = [
    r"Consumer Financial Protection (Act|Bureau)( of 2010)?",
    r"\b(the )?(CFPB|Bureau|CFPA)('s|\u2019s)?",
    r"\bRegulation [A-Z]+\b",
    r"\b(took action against|found that|alleged that|alleges that|in violation of|violated"
    r"|violating|violations? of)\b",
    r"\$[\d,.]+( million| billion)?",
    r"\b\d[\d,]*\b",
    r"\b(Act|Rule|Implementing)\b",
    r"\b(filed|initiated|issued|entered)( a| an)?( joint)?( lawsuit| complaint| order"
    r"| administrative proceeding)?( against)?",
    r"\b(the )?(amended |joint )?complaint(,? amended in \w+)?",
    r"\btook (separate )?actions? (today )?(against)?",
    r"\b(is )?order(ed|ing) (the company )?to pay\b.*?(?=[.;]|$)",
    r"\b(and )?the (Department of Justice|Federal Trade Commission|Attorneys? General[\w ]*)\b",
    r"\([^)]*\)",
]


def conduct(summary: str, company: str) -> str:
    """The part of a summary that says what the company did, without names, sums or law titles."""
    sentences = SENTENCE.split(summary)
    # a sentence about ending or waiving an order says nothing about the conduct
    relevant = [s for s in sentences if not re.search(r"terminated the|waived", s)] or sentences
    kept = [s for s in relevant if CONDUCT.search(s)][:MAX_SENTENCES] or relevant
    text = " ".join(kept)
    for name in re.split(r"[,;]| and ", company):
        if len(name.strip()) > 3:
            text = text.replace(name.strip(), "the company")
    for pattern in BOILERPLATE:
        text = re.sub(pattern, " ", text)
    return re.sub(r"\s+", " ", text).strip()


def actions(enforcement_copy: Path) -> pl.DataFrame:
    """One row per action with a summary: slug, company, filing year and its conduct text."""
    rows = []
    for line in (enforcement_copy / "actions.jsonl").read_text().splitlines():
        a = json.loads(line)
        if a.get("summary"):
            rows.append(
                {
                    "slug": a["slug"],
                    "company": a["company"],
                    "year": int(a["filed_on"][:4]),
                    "tags": a.get("products") or [],
                    "text": conduct(a["summary"], a["company"]),
                }
            )
    return pl.DataFrame(rows).filter(pl.col("text") != "")


def unit(vectors: list[list[float]]) -> np.ndarray:
    x = np.asarray(vectors, dtype=np.float64)
    return x / np.linalg.norm(x, axis=1, keepdims=True)


def unguided(x: np.ndarray, years: np.ndarray) -> list[dict[str, Any]]:
    """k-means on the embeddings (reduced to their main directions), for comparison: stability for
    each k, and how far each grouping follows era (the largest share of a group filed up to 2017,
    among groups of 20 or more)."""
    reduced = PCA(min(DIRECTIONS, len(x) - 1, x.shape[1]), random_state=SEED).fit_transform(x)
    rows = segments.stability(reduced, range(KS.start, min(KS.stop, len(x))))
    for row in rows:
        labels = segments.fit(reduced, row["k"])
        early = [
            float(np.mean(years[labels == g] <= 2017))
            for g in np.unique(labels)
            if np.sum(labels == g) >= 20
        ]
        row["most_early_group"] = round(max(early), 2) if early else None
    return rows


def assign(x: np.ndarray, book: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Each text's most similar and second most similar theme, and the gap between them."""
    similarity = x @ book.T
    order = np.argsort(-similarity, axis=1)
    rows = np.arange(len(x))
    gap = similarity[rows, order[:, 0]] - similarity[rows, order[:, 1]]
    return order[:, 0], order[:, 1], gap


def score_checks(checked: pl.DataFrame, frame: pl.DataFrame) -> dict[str, Any]:
    """How often the theme was right on the held-out actions that were read and judged.

    A verdict is about the themes the action had when it was read; an action whose themes have
    changed since (a new codebook) is counted as stale, and a stale check should be read again.
    """
    held_out = checked.filter(pl.col("sample") == "held-out").join(
        frame.select("slug", pl.col("theme").alias("now"), pl.col("second_theme").alias("now2")),
        on="slug",
        how="left",
    )
    stale = held_out.filter(
        (pl.col("now") != pl.col("theme")) | (pl.col("now2") != pl.col("second_theme"))
    ).height
    counts = Counter(held_out["verdict"].to_list())
    n = held_out.height
    first, second = counts.get("first", 0), counts.get("second", 0)
    low, high = stats.wilson(first, n) if n else (0.0, 0.0)
    return {
        "read": n,
        "first": first,
        "first_interval": [round(low, 3), round(high, 3)],
        "first_or_second": first + second,
        "unclear": counts.get("unclear", 0),
        "wrong": counts.get("wrong", 0),
        "stale": stale,
    }


def run(
    enforcement_copy: Path, out: Path, embed: Embed, embed_query: Embed, checks: Path | None = None
) -> dict[str, Any]:
    """Reduce each summary to its conduct, give it a theme, check against the tags, and save."""
    frame = actions(enforcement_copy)
    names = list(CODEBOOK)
    x = unit(embed(frame["text"].to_list()))
    first, second, gap = assign(x, unit(embed_query(list(CODEBOOK.values()))))
    frame = frame.with_columns(
        theme=pl.Series([names[i] for i in first]),
        second_theme=pl.Series([names[i] for i in second]),
        gap=pl.Series(gap.round(4)),
    )

    years = sorted(frame["year"].unique().to_list())
    themes: list[dict[str, Any]] = []
    for name in names:
        mine = frame.filter(pl.col("theme") == name).sort("gap", descending=True)
        counted = Counter(mine["year"].to_list())
        themes.append(
            {
                "theme": name,
                "description": CODEBOOK[name],
                "actions": mine.height,
                "by_year": {str(y): counted.get(y, 0) for y in years},
                "clearest": [
                    {"company": r["company"], "year": r["year"], "text": r["text"][:300]}
                    for r in mine.head(3).iter_rows(named=True)
                ],
            }
        )
    tags = []
    for tag, expected in TAG_CHECKS.items():
        tagged = frame.filter(pl.col("tags").list.contains(tag))
        if tagged.height:
            tags.append(
                {
                    "tag": tag,
                    "theme": expected,
                    "actions": tagged.height,
                    "first": int((tagged["theme"] == expected).sum()),
                    "first_or_second": int(
                        ((tagged["theme"] == expected) | (tagged["second_theme"] == expected)).sum()
                    ),
                }
            )
    out.mkdir(parents=True, exist_ok=True)
    frame.select("slug", "company", "year", "theme", "second_theme", "gap", "text").write_parquet(
        out / "action_themes.parquet"
    )
    result = {
        "actions": frame.height,
        "reading_check": score_checks(pl.read_csv(checks), frame)
        if checks and checks.exists()
        else None,
        "themes": sorted(themes, key=lambda t: -t["actions"]),
        "tag_checks": tags,
        "unguided": unguided(x, frame["year"].to_numpy()),
    }
    (out / "themes.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
