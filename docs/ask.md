# Ask Grumble: questions in plain English

`uv run grumble ask "Which three companies had the most mortgage complaints in 2024?"` answers
from the warehouse, and shows how it got the answer. It needs a local open model behind an
OpenAI-compatible endpoint (`GRUMBLE_ASK_ENDPOINT`; the tests here used qwen-fast, a Qwen 35B
mixture-of-experts model served with vLLM). It is a command, not part of the site, because the
site has no model to call.

The code is in [`src/grumble/ask.py`](../src/grumble/ask.py), and the prompts and questions are
in [`evals/ask/`](../evals/ask/).

## How it works

The model never writes SQL. It fills in a query form:

- which **metrics**: complaints, the on-time response rate, complaints about the credit bureaus,
  or their share;
- **grouped by** year, month, state, product family, product, company or channel;
- **filtered** to some states, products, companies or channels, and between two dates;
- **ordered** by one of those, with a limit.

Its reply is constrained to the form's JSON schema, so it can only name metrics and dimensions
that the [semantic layer](semantic-layer.md) defines. The code then checks the form, finds each
company's exact name (the largest company whose name contains the one asked about), and asks
MetricFlow for the SQL. That is the same definition of each metric that the site and the
dashboard use, so an answer here can't disagree with the site. For the question above it shows:

```
{"metrics": ["complaints"], "group_by": ["company"],
 "filters": [{"dimension": "product_family", "values": ["Mortgage"]}],
 "start": "2024-01-01", "end": "2024-12-31", "order_by": "complaints", "limit": 3}
note: ignored a company filter meaning any value: ['*']
{'company__company_name': 'Shellpoint Partners, LLC', 'complaints': 2714}
{'company__company_name': 'Mr. Cooper Group Inc.', 'complaints': 2080}
{'company__company_name': 'WELLS FARGO & COMPANY', 'complaints': 1485}
SELECT ... (the SQL MetricFlow wrote)
```

Two checks run on the form before the query does, and every change they make is printed as a
note:

- **Wildcards.** A filter value meaning "any" ("*", "all") is removed. The model wrote one in the
  example above.
- **Grounding.** A filter is kept only if the question names it: the company's first word, the
  state's name or its code in capitals, a product family's usual words ("student", "payday"), or
  the channel ("phone", "online"). The first version of the prompt gave example values, and the
  model copied them into questions that never mentioned them.

A question the form cannot answer (amounts of money, ages, causes, forecasts, opinions) should
come back as "not answerable" with a reason.

## How well it works

There are 60 questions, each with the form a right answer fills in. The known answer is whatever
that reference form returns on the data being scored, so the questions stay valid as the data
grows. An answer is right when it returns the same rows and values. For "top N" questions, any
row tied at the cut-off counts. The questions were written by Claude, an AI assistant.

- **Questions 1 to 50 (development)** were used to find faults. The first prompt, without the
  grounding check, got 37 of 45 answerable questions right. Six of the eight misses had invented
  filters. Prompt v2 dropped the example values and added the grounding check.
- **Questions 51 to 60 (held-out)** were written after those changes and before scoring them.

Three runs of prompt v2 with the same questions, since the model's answers vary a little from
run to run even at temperature 0:

| | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| Development, answerable (45) | 42 | 41 | 42 |
| Development, not answerable (5), refused | 5 | 5 | 5 |
| Held-out, answerable (9) | 7 | 7 | 5 |
| Held-out, not answerable (1), refused | 1 | 1 | 1 |

Each answer took about a second. Every run is in
[`evals/ask/results.jsonl`](../evals/ask/results.jsonl), with the prompt's hash, the model and
the checks in force; the last run's answers are in `evals/ask/runs/`.

**What still goes wrong**, from reading the misses:

- **"Lowest" or "fewest" ordered the wrong way.** The model sometimes leaves the order
  descending.
- **Invented filters that the grounding check can't catch,** because the question uses a word
  the filter shares: a "Credit reporting" filter on a question about the credit bureaus, a
  company called "CFPB" on a question that mentions the CFPB, "Washington" as both a state and a
  company.
- **Company names the lookup can't find.** The model wrote "Synchrony Bank" where the warehouse
  has "SYNCHRONY FINANCIAL", and "2023" as a company.
- **Several companies as separate filters.** Three separate filters must all hold, so the answer
  is empty. One filter with three values is what was meant.

Each of these has an obvious fix: retry when the answer is empty or a company isn't found, merge
filters on the same dimension, look up a shorter name. None was made, because the held-out
questions have now been seen, and a fix tuned to them would need new questions to measure.

## Limits

- **Only what the semantic layer defines.** Four metrics and seven dimensions. A question about
  issues, responses or enforcement actions is refused, or should be.
- **Questions written by an AI assistant.** They are not questions real users asked, and 10
  held-out questions are too few for a precise score: 7 of 9 right has a 95% interval of about
  45% to 94%.
- **Company lookup by name.** The largest company whose name contains the words wins. That is
  right for "Wells Fargo" and "Chase", and would be wrong for a small company whose name is
  inside a larger one's.
