"""Search the enforcement orders by words and by meaning (#75).

Each readable order is split into overlapping passages of about 150 words, each with the page it
starts on, and indexed with the company's name in front, since most pages never name it. A small
open embedding model (bge-small-en-v1.5, MIT, run on the CPU through fastembed) turns every passage
into a vector, stored in DuckDB next to the text. Three searches rank the orders:

- keyword: BM25 over the passages, with DuckDB's full-text search extension;
- meaning: cosine similarity between the question's vector and each passage's;
- combined: both rankings merged by reciprocal rank fusion.

An order's score is its best passage's, so a search returns orders with the passage that matched.
With about 20,000 passages an exact scan takes milliseconds, so no approximate index is used.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import duckdb

MODEL = "BAAI/bge-small-en-v1.5"
DIMENSIONS = 384
PASSAGE_WORDS = 150
STRIDE = 100  # passages overlap by 50 words, so a sentence is never only cut in two
FUSION_K = 60  # the usual constant for reciprocal rank fusion

Embed = Callable[[list[str]], list[list[float]]]


@dataclass(frozen=True)
class Passage:
    page: int  # 1-based, the page the passage starts on
    text: str


@dataclass(frozen=True)
class Hit:
    slug: str
    score: float
    passage_id: int


def passages(pages: Sequence[str]) -> list[Passage]:
    """Overlapping windows of words across the whole order, each with its starting page."""
    words: list[tuple[int, str]] = [(n, w) for n, text in enumerate(pages, 1) for w in text.split()]
    out = []
    for start in range(0, max(len(words) - (PASSAGE_WORDS - STRIDE), 1), STRIDE):
        window = words[start : start + PASSAGE_WORDS]
        if window:
            out.append(Passage(window[0][0], " ".join(w for _, w in window)))
    return out


def build(
    db: Path, orders: list[dict], pages_of: Callable[[str], list[str]], embed_passages: Embed
) -> int:
    """Write the search tables from scratch; returns the number of passages."""
    db.unlink(missing_ok=True)
    con = duckdb.connect(str(db))
    con.execute(
        "create table orders (slug varchar primary key, company varchar, filed_on date,"
        " title varchar, url varchar)"
    )
    # nosec: DIMENSIONS is a constant of this module, never input
    con.execute(
        f"create table passages (id integer primary key, slug varchar, page integer,"
        f" text varchar, indexed varchar, embedding float[{DIMENSIONS}])"
    )
    next_id = 0
    for o in orders:
        con.execute(
            "insert into orders values (?, ?, ?, ?, ?)",
            [o["slug"], o["company"], o["filed_on"], o["title"], o["url"]],
        )
        found = passages(pages_of(o["slug"]))
        if not found:
            continue
        # Most passages never name the company (only the first page does), so each is indexed
        # with the company in front: a question that names it can then find any page.
        indexed = [f"{o['company']}: {p.text}" for p in found]
        vectors = embed_passages(indexed)
        rows = [
            (next_id + i, o["slug"], p.page, p.text, ix, v)
            for i, (p, ix, v) in enumerate(zip(found, indexed, vectors, strict=True))
        ]
        con.executemany("insert into passages values (?, ?, ?, ?, ?, ?)", rows)
        next_id += len(rows)
    con.execute("install fts; load fts")
    con.execute("pragma create_fts_index('passages', 'id', 'indexed', stemmer = 'english')")
    con.close()
    return next_id


def _best_per_order(rows: list[tuple[str, float, int]], k: int) -> list[Hit]:
    best: dict[str, Hit] = {}
    for slug, score, pid in rows:
        if slug not in best or score > best[slug].score:
            best[slug] = Hit(slug, score, pid)
    return sorted(best.values(), key=lambda h: -h.score)[:k]


def keyword_scores(con: duckdb.DuckDBPyConnection, query: str) -> list[tuple[str, float, int]]:
    """(order, BM25 score, passage id) for every passage the words match."""
    con.execute("load fts")
    return con.execute(
        """
        select slug, score, id from (
            select slug, id, fts_main_passages.match_bm25(id, ?) as score from passages
        ) where score is not null
        """,
        [query],
    ).fetchall()


def meaning_scores(
    con: duckdb.DuckDBPyConnection, query_vector: list[float]
) -> list[tuple[str, float, int]]:
    """(order, cosine similarity, passage id) for every passage."""
    # nosec: DIMENSIONS is a constant of this module; the query vector is a ? parameter
    return con.execute(
        f"select slug, array_cosine_similarity(embedding, ?::float[{DIMENSIONS}]), id"
        " from passages",
        [query_vector],
    ).fetchall()


def keyword(con: duckdb.DuckDBPyConnection, query: str, k: int = 10) -> list[Hit]:
    return _best_per_order(keyword_scores(con, query), k)


def meaning(con: duckdb.DuckDBPyConnection, query_vector: list[float], k: int = 10) -> list[Hit]:
    return _best_per_order(meaning_scores(con, query_vector), k)


@dataclass(frozen=True)
class Found:
    passage_id: int
    slug: str
    page: int
    text: str


def top_passages(
    con: duckdb.DuckDBPyConnection, query: str, query_vector: list[float], k: int = 8
) -> list[Found]:
    """The k best passages, by reciprocal rank fusion of the two rankings of passages (not of
    orders), so an answer can draw on more than one passage of the same order."""
    scores: dict[int, float] = {}
    for rows in (keyword_scores(con, query), meaning_scores(con, query_vector)):
        ranked = sorted(rows, key=lambda r: -r[1])[:50]
        for rank, (_, _, pid) in enumerate(ranked, 1):
            scores[pid] = scores.get(pid, 0.0) + 1 / (FUSION_K + rank)
    best = sorted(scores, key=lambda pid: -scores[pid])[:k]
    found = []
    for pid in best:
        row = con.execute("select slug, page, text from passages where id = ?", [pid]).fetchone()
        if row:
            found.append(Found(pid, *row))
    return found


def combined(by_words: list[Hit], by_meaning: list[Hit], k: int = 10) -> list[Hit]:
    """Reciprocal rank fusion: each ranking adds 1 / (60 + rank) to an order's score. The best
    passage shown is the one meaning search found, if it found the order."""
    scores: dict[str, float] = {}
    passage: dict[str, int] = {}
    for ranking in (by_words, by_meaning):
        for rank, hit in enumerate(ranking, 1):
            scores[hit.slug] = scores.get(hit.slug, 0.0) + 1 / (FUSION_K + rank)
            passage[hit.slug] = hit.passage_id
    ranked = sorted(scores, key=lambda s: -scores[s])[:k]
    return [Hit(s, round(scores[s], 6), passage[s]) for s in ranked]


def recall_at(results: list[list[Hit]], relevant: list[set[str]], k: int = 5) -> float:
    """The share of searches whose relevant orders appear in the top k: each search counts the
    part of its relevant set that was found."""
    found = [
        len({h.slug for h in hits[:k]} & want) / len(want)
        for hits, want in zip(results, relevant, strict=True)
    ]
    return round(sum(found) / len(found), 3)
