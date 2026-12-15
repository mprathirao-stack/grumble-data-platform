"""Themes in the enforcement actions (#63), with a word-count embedder instead of the model."""

import json
import zlib
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from grumble import themes

WORDS = ["kickbacks", "remittance", "redlining", "penalty"]


def embed(texts: list[str]) -> list[list[float]]:
    """One dimension per word, plus a little fixed noise so no two texts are identical."""
    out = []
    for text in texts:
        rng = np.random.default_rng(zlib.crc32(text.encode()))
        counts = np.array([text.lower().count(w) for w in WORDS], dtype=float)
        out.append((counts + 0.05 + rng.random(len(WORDS)) * 0.05).tolist())
    return out


BOOK = {
    "Kickbacks": "kickbacks for referrals",
    "Transfers": "remittance transfer errors",
    "Discrimination": "redlining in lending",
    themes.NOT_DESCRIBED: "ordered to pay a penalty",
}

ACTIONS = [
    ("Acme Title", "Kickbacks", "The Bureau found that Acme Title paid kickbacks for referrals."),
    (
        "Bolt Money",
        "Transfers",
        "The Bureau found that Bolt Money failed to fix remittance errors.",
    ),
    ("Cove Bank", "Discrimination", "The complaint alleged that Cove Bank engaged in redlining."),
    ("Dune Corp", themes.NOT_DESCRIBED, "The CFPB fined Dune Corp a penalty."),
]


@pytest.fixture
def copy(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setattr(themes, "CODEBOOK", BOOK)
    monkeypatch.setattr(themes, "TAG_CHECKS", {"Remittances": "Transfers"})
    folder = tmp_path / "2026-12-10"
    folder.mkdir()
    lines = []
    for i in range(4):  # four actions of each kind, so the unguided check has enough to group
        for company, kind, summary in ACTIONS:
            name = f"{company} {i}"
            lines.append(
                {
                    "slug": f"{kind}-{i}".lower().replace(" ", "-"),
                    "company": name,
                    "filed_on": f"{2014 + i * 3}-05-01",
                    "summary": summary.replace(company, name) + " " + "x" * i,
                    "products": ["Remittances"] if kind == "Transfers" else [],
                }
            )
    lines.append({"slug": "empty", "company": "Empty", "filed_on": "2020-01-01", "summary": ""})
    (folder / "actions.jsonl").write_text("\n".join(json.dumps(a) for a in lines) + "\n")
    return folder


def test_conduct_keeps_what_was_done_without_names_sums_or_procedure():
    summary = (
        "On May 1, 2020, the Bureau issued a consent order against Acme Lending, LLC. "
        "The Bureau found that Acme Lending, LLC charged illegal fees of $2.5 million to 3,000 "
        "consumers, in violation of the Consumer Financial Protection Act of 2010. "
        "On July 1, 2025, the Bureau terminated the order."
    )
    text = themes.conduct(summary, "Acme Lending, LLC")
    assert "charged illegal fees" in text
    for gone in ("Acme", "$2.5", "3,000", "Consumer Financial Protection", "terminated", "2020"):
        assert gone not in text
    # with no sentence about conduct, the whole summary is used
    assert themes.conduct("The CFPB sued Bolt Corp.", "Bolt Corp") == "The sued the company."


def test_each_action_gets_its_theme_and_is_checked(copy: Path, tmp_path: Path):
    out = tmp_path / "themes"
    result = themes.run(copy, out, embed, embed)
    assert result["reading_check"] is None

    assigned = pl.read_parquet(out / "action_themes.parquet")
    assert assigned.height == 16  # the action without a summary is left out
    expected = {kind.lower().replace(" ", "-"): kind for _, kind, _ in ACTIONS}
    for slug, theme in assigned.select("slug", "theme").iter_rows():
        assert theme == expected[slug.rsplit("-", 1)[0]]
    assert {t["theme"]: t["actions"] for t in result["themes"]} == dict.fromkeys(BOOK, 4)
    assert result["tag_checks"] == [
        {"tag": "Remittances", "theme": "Transfers", "actions": 4, "first": 4, "first_or_second": 4}
    ]
    assert result["unguided"]
    assert (out / "themes.json").exists()

    # verdicts on three held-out actions and one tuning action; one verdict was given when the
    # action had another theme, so it is stale
    checked = (
        assigned.filter(pl.col("slug").is_in(["kickbacks-0", "transfers-0", "discrimination-0"]))
        .select("slug", "theme", "second_theme")
        .with_columns(sample=pl.lit("held-out"), verdict=pl.lit("first"), note=pl.lit(""))
    )
    checked = pl.concat(
        [
            checked.with_columns(
                theme=pl.when(pl.col("slug") == "transfers-0")
                .then(pl.lit("Kickbacks"))
                .otherwise(pl.col("theme")),
                verdict=pl.when(pl.col("slug") == "transfers-0")
                .then(pl.lit("wrong"))
                .otherwise(pl.col("verdict")),
            ),
            checked.head(1).with_columns(sample=pl.lit("tuning")),
        ]
    )
    file = tmp_path / "checked.csv"
    checked.write_csv(file)
    read = themes.run(copy, out, embed, embed, file)["reading_check"]
    assert (read["read"], read["first"], read["wrong"], read["stale"]) == (3, 2, 1, 1)
