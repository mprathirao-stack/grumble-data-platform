"""Fine-tuning a small model to read the orders (#79): which values become training labels, and
reading the small model's reply. No model, GPU or network is used."""

import json
from pathlib import Path

import pytest

from grumble.orders import finetune
from grumble.orders.schema import OrderRecord

EVALS = Path(__file__).resolve().parent.parent / "evals" / "orders"


def record(**fields) -> OrderRecord:
    empty = {"laws": [], "conduct": [], "changes": [], "civil_penalty_usd": None,
             "redress_usd": None, "disgorgement_usd": None, "term_years": None}  # fmt: skip
    return OrderRecord.model_validate(empty | fields)


PAGES = [
    "UNITED STATES OF AMERICA CONSUMER FINANCIAL PROTECTION BUREAU",
    "Respondent violated the Truth in Lending Act, 15 U.S.C. 1638, by failing to disclose the APR.",
    "Respondent must pay a civil money penalty of $40,000 to the Bureau.",
]

READING = record(
    laws=[
        {"value": "TILA", "quote": "violated the Truth in Lending Act", "page": 2},
        {"value": "FCRA", "quote": "the Fair Credit Reporting Act", "page": 2},  # not in the order
    ],
    civil_penalty_usd={"value": 40000, "quote": "civil money penalty of $40,000", "page": 3},
)


def verdict(ok: bool) -> dict:
    return {"verified": ok}


def test_raw_labels_keep_only_values_whose_quote_is_in_the_order():
    kept = finetune.keep(READING, PAGES)
    assert [law.value for law in kept.laws] == ["TILA"]
    assert kept.civil_penalty_usd is not None and kept.civil_penalty_usd.value == 40000
    assert finetune.values(READING) == 3
    assert finetune.values(kept) == 2


def test_checked_labels_also_drop_what_the_verifier_rejected():
    # verdicts come in claim order: the lists' values first, then the single values
    verdicts = [verdict(True), verdict(False), verdict(False)]
    kept = finetune.keep(READING, PAGES, verdicts)
    assert [law.value for law in kept.laws] == ["TILA"]
    assert kept.civil_penalty_usd is None


def test_verdicts_must_match_the_values():
    with pytest.raises(ValueError, match="2 verdicts for 3 values"):
        finetune.keep(READING, PAGES, [verdict(True), verdict(True)])


def test_a_reply_wrapped_in_a_code_fence_is_read():
    body = READING.model_dump_json()
    assert finetune.parse(f"Here is the record:\n```json\n{body}\n```") == READING


def test_a_reply_without_a_valid_record_is_refused():
    with pytest.raises(ValueError, match="no JSON object"):
        finetune.parse("I cannot read this order.")
    with pytest.raises(ValueError):
        finetune.parse('{"laws": "TILA"}')


def test_the_training_set_never_overlaps_the_evaluation_sample():
    train = set(json.loads((EVALS / "train.json").read_text())["orders"])
    sample = {o["slug"] for o in json.loads((EVALS / "sample.json").read_text())["orders"]}
    assert len(train) == 100
    assert not train & sample


def test_a_quote_over_the_limit_is_cut_to_its_first_400_characters():
    data = json.loads(READING.model_dump_json())
    data["laws"][0]["quote"] = "violated the Truth in Lending Act " * 20
    parsed = finetune.parse(json.dumps(data))
    assert len(parsed.laws[0].quote) == finetune.QUOTE_LIMIT
    assert data["laws"][0]["quote"].startswith(parsed.laws[0].quote)
