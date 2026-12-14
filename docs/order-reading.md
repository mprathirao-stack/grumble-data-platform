# Reading the enforcement orders

The CFPB's enforcement action pages state the money ordered. The orders themselves, signed PDFs of
about 25 pages each, state much more: which laws the case was about, what the company did, and what
it must change. Grumble reads them with a local open-weights model, checks every value with a
second model, and scores the result against an answer key. No person is in the loop. This page
covers how that works and how well it does.

## What is read

Each order becomes a record with fixed fields ([field guide](../evals/orders/field-guide.md)):

| Field | What it holds |
|---|---|
| laws | The laws the case was about, from a list of 15 (CFPA, TILA, FCRA, FDCPA and so on) |
| conduct | What the company did, from 12 kinds (deceptive marketing, unlawful fees, debt collection and so on) |
| changes | What the order requires, from 7 kinds (stop the conduct, a compliance program, refunds and so on) |
| civil_penalty_usd, redress_usd, disgorgement_usd | Whole dollars as ordered |
| term_years | How long the order stays in force, when it says |

Every value carries a quote copied from the order and the page it is on. The lists are closed on
purpose: an answer can then be scored without judging free text
([D17](decisions.md#d17-orders-read-by-a-local-model-into-closed-fields-each-with-its-evidence-2026-12-14-accepted)).

## How it works

1. **Choose the document.** An action page links several documents; the order is the consent
   order, or else the stipulated or final judgment. Terminations, dismissals and complaints are
   never the order. 343 of the 386 actions link one.
2. **Keep only readable orders.** Some orders are scanned images without text, and a few links
   point to the wrong document; an order needs at least 5 pages and about 500 characters a page.
3. **Read.** Qwen4-35B-A3B (Apache 2.0) reads the whole order, its reply held to the record's JSON
   schema and validated.
4. **Check the quotes.** A value whose quote is not on its page is not published.
5. **Check with a second model.** Gemma 4 26B (Apache 2.0), a different family, sees one value at a
   time with the cited pages and says whether they support it. Only values that pass both checks
   are published; the rest are kept as unverified.
6. **Read once.** Orders do not change, so each reading is stored by the document's SHA-256, the
   prompt and the model, and a rerun reads only what is new
   ([D19](decisions.md#d19-each-order-is-read-once-outside-the-daily-run-2026-12-14-accepted)).

```
uv run python -m grumble.orders read v2      # every order, once; a rerun reads only what is new
uv run python -m grumble.orders extract v2   # the 30 sample orders, for the evaluation
uv run python -m grumble.orders verify v2    # the second model's check (needs GRUMBLE_AI_BOX)
uv run python -m grumble.orders score v2     # against the answer key; appended to results.jsonl
```

## The evaluation

**The sample.** 30 readable orders drawn with a fixed seed, spread over the years 2013 to 2025
([sample.json](../evals/orders/sample.json)). Six orders were passed over on the way: scanned,
mislabelled or too short. No 2012 order is in the sample, because the 2012 orders drawn were all
scanned.

**The answer key is model-made.** Claude drafted a record for each sample order, with a quote for
every value. A second, independent Claude pass then checked each draft against the order and the
final field guide, and answered every question the drafter raised
([answers/](../evals/orders/reference/answers/)). The check changed 8 of 353 values. No person
checked the key, so its errors are unknown; the scores below measure agreement with a stronger
model, not truth
([D18](decisions.md#d18-a-model-made-answer-key-and-a-second-model-as-the-check-2026-12-14-accepted)).

**Prompt versions.** Each version is a file in [prompts/](../evals/orders/prompts/); every run
keeps the exact prompt it used, its fingerprint, the model and the reply limit
([runs/](../evals/orders/runs/)), and every score is a line in
[results.jsonl](../evals/orders/results.jsonl). v2 changed two things from v1: the field guide's
rules for hard cases (laws alleged in settlements, cents, suspended or credited amounts, terms),
and a higher reply limit, after v1's answer for one order was cut off.

## Results

Lists are scored as sets (precision: share of the model's values that are right; recall: share of
the key's values it found). Amounts and the term are right when they equal the key, or both are
empty.

| | v1 | v2 |
|---|---|---|
| Orders answered | 29 of 30 | |
| Laws, F1 (precision / recall) | 0.97 (0.96 / 0.98) | |
| Conduct, F1 | 0.82 (0.80 / 0.83) | |
| Changes, F1 | 0.93 (0.94 / 0.91) | |
| Civil penalty right | 97% | |
| Redress right | 90% | |
| Disgorgement right | 97% | |
| Term right | 87% | |
| Time per order | 18 to 57 s (16.5 min for 30) | |

**What the checks do (v1).** Of the model's 288 values:

| Check | Result |
|---|---|
| Quote check alone | 11 values sent to review; they were right as often as the rest (91%), so a missing quote mostly means a paraphrase, not an invented value |
| Gemma's check | 243 published, 94.7% right (against about 90% before the check); 45 held back, which caught 13 of the 26 wrong values and also held back 32 right ones |

So the second model halves the wrong values that reach the site, at the cost of holding back
about one right value in eight.

## Limits

- The answer key is model-made (above). A person checking a few orders would measure how far to
  trust it.
- Scanned orders are not read until there is OCR.
- Conduct is the weakest field: the kinds overlap (unlawful fees and deceptive marketing often
  describe the same practice).
- The two models take turns on one machine, so a check means loading the second model for a few
  minutes.
