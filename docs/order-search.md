# Searching the enforcement orders

The enforcement orders read in [#62](order-reading.md) can be searched in three ways: by their
words, by meaning, and by both combined. A search for "hidden fees" should also find orders that
say "undisclosed charges". This page covers how search works and how well each way does on 30 test
searches.

```
uv run python -m grumble.orders fetch          # download every order not stored yet
uv run python -m grumble.orders index          # split, embed and index every readable order
uv run python -m grumble.orders search "lender kept refunds owed to troops"
uv run python -m grumble.orders score-search   # the 30 test searches; appended to results.jsonl
```

## How it works

1. **The orders.** 343 actions link an order. 307 have a text layer; the other 36 are scanned
   images, which are not searched until there is OCR.
2. **Passages.** Each order is split into windows of 150 words that overlap by 50, so a sentence is
   never only cut in two. Each passage keeps the page it starts on, for citations, and is indexed
   with the company's name in front. The PDFs' text
   has no paragraph breaks to split on. That gives 18,652 passages.
3. **Keyword search.** BM25 over the passages, with DuckDB's full-text search extension and an
   English stemmer ("charges" also finds "charged").
4. **Meaning search.** bge-small-en-v1.5 (MIT licence, 33M parameters) turns each passage and each
   search into a vector of 384 numbers, through fastembed (Apache 2.0) on the CPU. A search ranks
   passages by cosine similarity. Indexing all 307 orders takes about 10 minutes, and no GPU or
   model server is needed.
5. **Combined.** Both rankings merged by reciprocal rank fusion: each list adds 1 / (60 + rank) to
   an order's score.
6. **From passages to orders.** An order's score is its best passage's, so every result comes with
   the passage that matched.

Everything is in one DuckDB file next to the data, with no search service to run. With about 19,000
passages an exact scan takes milliseconds, so no approximate vector index is used.

## The test searches

30 searches, one for each order in the [#62 sample](../evals/orders/sample.json), written the way a
person might search without knowing the company ([queries.json](../evals/search/queries.json)).
Twenty describe the conduct in everyday words; ten use some of the order's own terms. Each lists
the orders that are right answers, up to four. The searches were written by a model (Claude)
from the orders' text, which was kept away from the search code and results. The right answers
were checked by searching all 343 orders' text with grep, not by a person.

That check changed ten searches. Five were made more specific because other orders fit them just as
well: five mortgage insurers have near-identical 2013 judgments, for example, and five Arizona title
lenders near-identical orders. Five gained more right answers. A few searches now name a detail
such as a fine or a count of consumers, which favours keyword search.

## Results

The score is recall in the top 5: the share of each search's right answers among the first five
orders returned, averaged over the searches.

| | Keyword | Meaning | Combined |
|---|---|---|---|
| All 30 searches | 78% | 72% | **85%** |
| Everyday words (20) | 78% | 73% | **88%** |
| Some of the order's terms (10) | 80% | 70% | 80% |

- **Combined search does best.** The two ways fail on different searches. Meaning search found
  "law firm … threatened them with criminal charges" and the Michigan title company; keyword
  search found "app-based bank was slow to mail back leftover balances" and the job-training
  lender. Combined found one search that neither found alone.
- **Meaning search alone did worse than keywords,** even on everyday wording. A small model reading
  150-word windows of legal text loses details that one rare word catches. A larger embedding
  model is the obvious next test.
- **Three searches fail every way.** Two are about alleged or found violations of an earlier order, which is a
  relationship between two documents, not something one passage says. One relies on a state that
  the order mentions only as where the court sits.

Every run is a line in [results.jsonl](../evals/search/results.jsonl), with each search's top five
for each way of searching.

Since [#76](order-answers.md), each passage is indexed with its company's name in front, because
questions usually name the company and most pages don't. The test searches name no company, so
this changed their scores only by about one search: keyword 75%, meaning 73%, combined 83%.

## Limits

- 30 searches is a small test: one search moves a score by about 3 points.
- The right answers were checked with grep, which finds what the words say. An order that fits a
  search in other words could be missing from its list, which would lower the scores unfairly.
- Scanned orders are not searched.
