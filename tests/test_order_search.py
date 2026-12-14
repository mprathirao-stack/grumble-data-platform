"""Searching the enforcement orders (#75): splitting, the three searches, fusion and the score.
A stand-in embedder (words hashed into buckets) keeps the tests fast and offline."""

import hashlib

import duckdb
import pytest

from grumble.orders import search

SYNONYMS = {"concealed": "hidden", "costs": "fees"}  # what a real embedding model would learn


def fake_embed(texts: list[str]) -> list[list[float]]:
    out = []
    for text in texts:
        v = [0.0] * search.DIMENSIONS
        for w in text.lower().split():
            w = SYNONYMS.get(w.strip(".,"), w.strip(".,"))
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % search.DIMENSIONS] += 1.0
        out.append(v)
    return out


ORDERS = {
    "ada-bank": ["The bank charged hidden fees on checking accounts.", "It must refund consumers."],
    "rex-collect": ["The collector called consumers at work and threatened arrest."],
    "acme-loans": ["The lender misstated the annual percentage rate on auto loans."],
}


@pytest.fixture
def con(tmp_path):
    db = tmp_path / "search.duckdb"
    orders = [
        {"slug": s, "company": s, "filed_on": "2020-01-01", "title": "Consent order", "url": "u"}
        for s in ORDERS
    ]
    assert search.build(db, orders, lambda s: ORDERS[s], fake_embed) == 3
    with duckdb.connect(str(db), read_only=True) as c:
        yield c


def test_passages_overlap_cover_every_word_and_keep_the_page_they_start_on():
    pages = [" ".join(f"a{i}" for i in range(120)), " ".join(f"b{i}" for i in range(120))]
    found = search.passages(pages)
    assert [p.page for p in found] == [1, 1]  # windows start at words 0 and 100, both on page 1
    assert found[0].text.split()[-1] == "b29"  # 150 words: all of page 1 and 30 of page 2
    assert found[1].text.split()[0] == "a100"  # 50 words shared with the first window
    assert found[1].text.split()[-1] == "b119"  # the last word is covered


def test_a_short_order_is_one_passage_and_an_empty_one_none():
    assert len(search.passages(["only a few words here"])) == 1
    assert search.passages([""]) == []


def test_keyword_search_needs_the_words_and_meaning_search_does_not(con):
    assert search.keyword(con, "concealed costs") == []
    by_meaning = search.meaning(con, fake_embed(["concealed costs"])[0])
    assert by_meaning[0].slug == "ada-bank"


def test_keyword_search_finds_and_stems(con):
    assert search.keyword(con, "threatening arrests")[0].slug == "rex-collect"


def test_fusion_ranks_an_order_found_by_both_first():
    a, b, c = (search.Hit(s, 1.0, i) for i, s in enumerate(["a", "b", "c"]))
    merged = search.combined([b, a], [b, c])
    assert merged[0].slug == "b"
    assert {h.slug for h in merged} == {"a", "b", "c"}


def test_recall_counts_the_share_of_each_searchs_relevant_orders_in_the_top_k():
    hit = lambda s: search.Hit(s, 1.0, 0)  # noqa: E731
    results = [[hit("a"), hit("x")], [hit("y")]]
    assert search.recall_at(results, [{"a", "b"}, {"z"}], k=5) == 0.25
