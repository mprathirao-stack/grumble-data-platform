"""Which complaint company names are the same company? (#42)

The CFPB lists a company under the name it registered on the portal, and some companies appear
more than once: "Flagstar Bank, N.A." and "Flagstar Bank, National Association", or a name in
upper and in lower case. Others share a name but are different firms: "Merchants Credit
Corporation" in Washington and "Merchants Credit LLC" in Illinois.

This links the names with Splink (MIT), a probabilistic record-linkage library on DuckDB, in the
Fellegi-Sunter way. Every pair of names that share a first word or their first five letters is
compared on:

- the name: the same apart from case and punctuation ("SETERUS INC", "Seterus, Inc."), the same
  apart from its legal form as well ("Inc." or "LLC": `match.key`), or similar by Jaro-Winkler;
- the CFPB's own qualifier in brackets, such as "(OR)" or "(Nevada)": neither name has one, both
  have the same one, or not. The CFPB adds one when a new company's name is already taken, so
  "or not" is strong evidence of two companies; its weight is set by hand (QUALIFIER_DIFFERS_M);
- where their complaints come from (the share from each state, compared by cosine similarity);
- what their complaints are about (the share in each product family, the same way).

Each level of each comparison gets a weight from two chances: how often it happens between two
names of the same company (m) and between two random names (u). The u chances come from a million
random pairs, except for identical cleaned names, too rare to sample, whose chance is counted
over all pairs. The m chances come from the checked pairs (checked by an AI assistant) in
`evals/company-links/labels.csv` that are the same company, with half an extra count per level so
that no level is impossible. Splink's
usual unsupervised training (expectation maximisation) was tried first and learned nothing useful:
same-company pairs are too rare (about 30 in 34 million pairs) for it to find them on its own.

The prior (the chance that two random names are the same company) comes from the same labels:
the share of identical cleaned names that were the same company, times the number of such pairs,
over all pairs. No pair outside identical names was the same company in the sample.

The groups are a proposal and are not used by the site.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

import duckdb
import polars as pl
import splink.comparison_level_library as cll
import splink.comparison_library as cl
from splink import DuckDBAPI, Linker, SettingsCreator, block_on

from grumble.match import key

LINK_ABOVE = 0.5  # a pair at or above this is a link, and linked names form a group
PSEUDO_COUNT = 0.5  # added to each level's count of same-company pairs, so none is impossible
# Set by hand, not learned: the share of same-company pairs where one name has a qualifier the
# other lacks, or a different one. The CFPB adds a qualifier when a new company's name is taken,
# and all 12 decided such pairs in the checked sample were different companies.
QUALIFIER_DIFFERS_M = 0.001
RANDOM_PAIRS = 1_000_000
SEED = 7
_QUALIFIER = re.compile(r"\(([^)]*)\)")


def clean(name: str) -> str:
    """`match.key` without the brackets, and without a trailing ", The"."""
    words = key(_QUALIFIER.sub(" ", name)).split()
    if len(words) > 1 and words[-1] == "the":
        words = key(" ".join(words[:-1])).split()
    return " ".join(words)


def qualifier(name: str) -> str | None:
    """The text of the first bracket, lower case, unless it only says the company closed."""
    for found in _QUALIFIER.findall(name):
        text = found.strip().lower()
        if text and text != "closed":
            return text
    return None


def companies(con: duckdb.DuckDBPyConnection) -> pl.DataFrame:
    """One row per complaint company: its name, cleaned name, words, qualifier, and the share of
    its complaints from each state and in each product family."""
    names = con.sql(
        "select company_key as unique_id, company_name as name, complaints_all_time as complaints"
        " from gold.dim_company order by company_key"
    ).pl()
    mixes = {}
    for column, source in (
        ("state", "f.state"),
        ("family", "p.product_family"),
    ):
        counts = con.sql(
            f"""
            select f.company_key as unique_id, {source} as value, count(*) as n
            from gold.fct_complaints f join gold.dim_product p using (product_key)
            where {source} is not null
            group by all
            """  # nosec: column names from the tuple above, not from input
        ).pl()
        values = sorted(counts["value"].unique().to_list())
        wide = (
            counts.pivot("value", index="unique_id", values="n")
            .fill_null(0)
            .select("unique_id", *values)
        )
        total = wide.select(pl.sum_horizontal(values)).to_series()
        mixes[column] = wide.select(
            "unique_id",
            pl.concat_arr([pl.col(v) / total for v in values]).alias(f"{column}_mix"),
        )
    frame = names
    for mix in mixes.values():
        frame = frame.join(mix, on="unique_id", how="left")
    cleaned = [clean(n) for n in frame["name"]]
    return frame.with_columns(
        key=pl.Series(cleaned),
        plain=pl.Series(
            [" ".join(re.sub(r"[^a-z0-9]+", " ", n.lower()).split()) for n in frame["name"]]
        ),
        qualifier=pl.Series([qualifier(n) for n in frame["name"]], dtype=pl.String),
        first_word=pl.Series([c.split()[0] if c else None for c in cleaned], dtype=pl.String),
        prefix=pl.Series([c.replace(" ", "")[:5] or None for c in cleaned], dtype=pl.String),
    )


def settings() -> SettingsCreator:
    return SettingsCreator(
        link_type="dedupe_only",
        comparisons=[
            cl.CustomComparison(
                output_column_name="key",
                comparison_levels=[
                    cll.NullLevel("key"),
                    cll.ExactMatchLevel("plain").configure(
                        label_for_charts="The same name apart from case and punctuation"
                    ),
                    cll.ExactMatchLevel("key").configure(
                        label_for_charts="The same name apart from its legal form"
                    ),
                    cll.JaroWinklerLevel("key", 0.95),
                    cll.JaroWinklerLevel("key", 0.88),
                    cll.ElseLevel(),
                ],
            ),
            cl.CustomComparison(
                output_column_name="qualifier",
                comparison_levels=[
                    cll.CustomLevel(
                        '"qualifier_l" IS NULL AND "qualifier_r" IS NULL',
                        label_for_charts="Neither name has a qualifier",
                    ),
                    cll.CustomLevel(
                        '"qualifier_l" = "qualifier_r"', label_for_charts="The same qualifier"
                    ),
                    cll.ElseLevel(),
                ],
            ),
            cl.CosineSimilarityAtThresholds("state_mix", [0.9, 0.6, 0.3]),
            cl.CosineSimilarityAtThresholds("family_mix", [0.9, 0.5]),
        ],
        blocking_rules_to_generate_predictions=[block_on("first_word"), block_on("prefix")],
        retain_intermediate_calculation_columns=True,
    )


def _linker(frame: pl.DataFrame, model: SettingsCreator | dict[str, Any]) -> Linker:
    db = DuckDBAPI()
    columns = frame.drop("name", "complaints")
    return Linker(db.register(columns.to_arrow(), table_name="companies"), model, log_level=40)


def candidates(linker: Linker) -> pl.DataFrame:
    """Every blocked pair with its comparison levels (gamma columns) and probability."""
    frame = pl.from_arrow(linker.inference.predict().as_pyarrow_table())
    if not isinstance(frame, pl.DataFrame):
        raise TypeError("Splink's predictions did not convert to a Polars frame")
    gammas = [c for c in frame.columns if c.startswith("gamma_")]
    return frame.select("unique_id_l", "unique_id_r", *gammas, "match_probability")


def ordered(pairs: pl.DataFrame) -> pl.DataFrame:
    """Each pair with the smaller id on the left, as Splink writes them."""
    low = pl.min_horizontal("unique_id_l", "unique_id_r")
    high = pl.max_horizontal("unique_id_l", "unique_id_r")
    return pairs.with_columns(unique_id_l=low, unique_id_r=high)


def train(frame: pl.DataFrame, labels: pl.DataFrame, total_pairs: int) -> dict[str, Any]:
    """The model: u from random pairs, m and the prior from the labelled pairs."""
    linker = _linker(frame, settings())
    linker.training.estimate_u_using_random_sampling(max_pairs=RANDOM_PAIRS, seed=SEED)
    model = linker.misc.save_model_to_json()
    scored = candidates(linker)
    same = ordered(labels.filter(pl.col("decision") == "same")).join(
        scored, on=["unique_id_l", "unique_id_r"]
    )
    for comparison in model["comparisons"]:
        levels = [lv for lv in comparison["comparison_levels"] if not lv.get("is_null_level")]
        gamma = same[f"gamma_{comparison['output_column_name']}"]
        seen = gamma.filter(gamma >= 0)
        for i, level in enumerate(levels):
            value = len(levels) - 1 - i  # the first level listed is the highest gamma
            count = int((seen == value).sum())
            level["m_probability"] = (count + PSEUDO_COUNT) / (
                len(seen) + PSEUDO_COUNT * len(levels)
            )

    qualifier_else = model["comparisons"][1]["comparison_levels"][-1]
    qualifier_else["m_probability"] = QUALIFIER_DIFFERS_M
    qualifier_else["fix_m_probability"] = True

    # identical names: too rare for random sampling, so their u is counted over all pairs (they
    # all share a first word, so all are among the candidates); the share of them that were the
    # same company sets the prior
    key_levels = [
        lv for lv in model["comparisons"][0]["comparison_levels"] if not lv.get("is_null_level")
    ]
    identical_values = (len(key_levels) - 1, len(key_levels) - 2)  # the two "same name" levels
    for value in identical_values:
        level = key_levels[len(key_levels) - 1 - value]
        level["u_probability"] = (
            max(scored.filter(pl.col("gamma_key") == value).height, 1) / total_pairs
        )
    exact_pairs = scored.filter(pl.col("gamma_key").is_in(identical_values)).height
    decided = (
        ordered(labels)
        .join(scored, on=["unique_id_l", "unique_id_r"])
        .filter(pl.col("gamma_key").is_in(identical_values) & (pl.col("decision") != "unsure"))
    )
    same_count = int((decided["decision"] == "same").sum())
    share = same_count / decided.height if decided.height else 0.0
    model["probability_two_random_records_match"] = max(share * exact_pairs / total_pairs, 1e-9)
    return model


def link(frame: pl.DataFrame, model: dict[str, Any]) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Every blocked pair with its probability, and each name's group at LINK_ABOVE."""
    linker = _linker(frame, copy.deepcopy(model))
    predicted = linker.inference.predict()
    groups = linker.clustering.cluster_pairwise_predictions_at_threshold(
        predicted, threshold_match_probability=LINK_ABOVE
    )
    names = frame.select("unique_id", "name", "complaints")
    pairs = pl.from_arrow(predicted.as_pyarrow_table())
    clusters = pl.from_arrow(groups.as_pyarrow_table())
    if not isinstance(pairs, pl.DataFrame) or not isinstance(clusters, pl.DataFrame):
        raise TypeError("Splink's output did not convert to Polars frames")
    pairs = (
        pairs.select("unique_id_l", "unique_id_r", "match_probability", "match_weight")
        .join(names.rename(lambda c: f"{c}_l"), on="unique_id_l")
        .join(names.rename(lambda c: f"{c}_r"), on="unique_id_r")
        .sort("match_probability", "unique_id_l", "unique_id_r", descending=[True, False, False])
    )
    clusters = clusters.select("unique_id", "cluster_id").join(names, on="unique_id")
    return pairs, clusters.sort("cluster_id", "unique_id")


def confusion(scored: pl.DataFrame, labels: pl.DataFrame) -> dict[str, int]:
    """Decided labels against the links at LINK_ABOVE (unsure labels left out)."""
    joined = ordered(labels.filter(pl.col("decision") != "unsure")).join(
        scored.select("unique_id_l", "unique_id_r", "match_probability"),
        on=["unique_id_l", "unique_id_r"],
        how="left",
    )
    linked = joined["match_probability"].fill_null(0.0) >= LINK_ABOVE
    same = joined["decision"] == "same"
    return {
        "true_links": int((linked & same).sum()),
        "false_links": int((linked & ~same).sum()),
        "missed": int((~linked & same).sum()),
        "true_rejections": int((~linked & ~same).sum()),
    }


def cross_validate(frame: pl.DataFrame, labels: pl.DataFrame, total_pairs: int) -> dict[str, Any]:
    """Two folds (odd and even pair numbers): train on one, score the other, add up."""
    totals = {"true_links": 0, "false_links": 0, "missed": 0, "true_rejections": 0}
    for fold in (0, 1):
        held_out = labels.filter(pl.col("pair") % 2 == fold)
        model = train(frame, labels.filter(pl.col("pair") % 2 != fold), total_pairs)
        pairs, _ = link(frame, model)
        for k, v in confusion(pairs, held_out).items():
            totals[k] += v
    linked = totals["true_links"] + totals["false_links"]
    same = totals["true_links"] + totals["missed"]
    return {
        **totals,
        "precision": round(totals["true_links"] / linked, 3) if linked else None,
        "recall": round(totals["true_links"] / same, 3) if same else None,
    }


def write(pairs: pl.DataFrame, clusters: pl.DataFrame, out: Path) -> dict[str, Any]:
    """Save the links and groups, and return a summary."""
    out.mkdir(parents=True, exist_ok=True)
    links = pairs.filter(pl.col("match_probability") >= LINK_ABOVE)
    links.write_parquet(out / "company_links.parquet")
    clusters.write_parquet(out / "company_groups.parquet")
    sizes = clusters.group_by("cluster_id").len()
    joined = sizes.filter(pl.col("len") > 1)
    return {
        "names": clusters.height,
        "pairs_compared": pairs.height,
        "links": links.height,
        "groups_of_two_or_more": joined.height,
        "names_in_those_groups": int(joined["len"].sum()),
        "largest_group": max(sizes["len"].to_list(), default=0),
    }


def run(con: duckdb.DuckDBPyConnection, labels_csv: Path, out: Path) -> dict[str, Any]:
    """Cross-validate on the labels, train on all of them, link every name, and save it all."""
    frame = companies(con)
    labels = pl.read_csv(labels_csv)
    total = frame.height * (frame.height - 1) // 2
    checked = cross_validate(frame, labels, total)
    model = train(frame, labels, total)
    pairs, clusters = link(frame, model)
    summary = write(pairs, clusters, out) | {"cross_validated": checked}
    (out / "company_links_model.json").write_text(json.dumps(model, indent=2) + "\n")
    (out / "company_links.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary
