# Reading the enforcement orders

The CFPB's enforcement action pages state the money ordered. The orders themselves, signed PDFs of
about 25 pages each, state much more: which laws the case was about, what the CFPB found or alleged, and what
the company must change. Grumble reads them with a local open-weights model, checks every value with a
second model, and scores the result against an answer key. No person is in the loop. This page
covers how that works and how well it does.

## What is read

Each order becomes a record with fixed fields ([field guide](../evals/orders/field-guide.md)):

| Field | What it holds |
|---|---|
| laws | The laws the case was about, from a list of 15 (CFPA, TILA, FCRA, FDCPA and so on) |
| conduct | What the CFPB found or alleged, from 12 kinds (deceptive marketing, unlawful fees, debt collection and so on) |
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
| Orders answered | 29 of 30 | 30 of 30 |
| Laws, F1 (precision / recall) | 0.97 (0.96 / 0.98) | 0.98 (0.96 / 1.00) |
| Conduct, F1 | 0.82 (0.80 / 0.83) | 0.87 (0.83 / 0.91) |
| Changes, F1 | 0.93 (0.94 / 0.91) | 0.93 (0.96 / 0.90) |
| Civil penalty right | 97% | 100% |
| Redress right | 90% | 97% |
| Disgorgement right | 97% | 97% |
| Term right | 87% | 97% |
| Time per order | 18 to 57 s (16.5 min for 30) | 19 to 108 s (16.8 min for 30) |

**A caution on v2's gain.** v2's hard-case rules were written while drafting the answer key for
these same 30 orders, and the key follows the same rules. Part of the gain is the model learning
the key's conventions (how to count a suspended penalty, when a term is null), not reading
better. A fresh sample would measure it cleanly.

**What the checks do.**

| | v1 | v2 |
|---|---|---|
| Values recorded | 288 | 289 |
| Quote check: sent to review | 11, right as often as the rest (91%) | 12, right as often as the rest (92%) |
| Right before Gemma's check | 91% | 93% |
| Published after Gemma's check | 243, 94.7% right | 252, 94.8% right |
| Held back | 45: 13 wrong, 32 right | 37: 7 wrong, 30 right |

A missing quote mostly means a paraphrase, not an invented value, so the quote check alone does
not separate right from wrong. Gemma's check does: with v1 it stopped half the wrong values, with
v2 about a third. Either way it costs about 30 right values held back, so on the site a held-back
value should show as unverified rather than disappear.

## Examples

Every order in the sample, as v2 read it. † marks a value Gemma did not verify; it would be shown
as unverified. "–" means the order states none. The order links go to the CFPB's PDFs, so any
row can be checked against its source. Conduct and laws are the fixed kinds from the
[field guide](../evals/orders/field-guide.md); "CFPA" is the Consumer Financial Protection Act.
The table is made by `uv run python evals/orders/examples.py . v2`.

The conduct column gives the kind of conduct the CFPB found or alleged in each order. Many companies settle without
admitting or denying it.

| Year | Order | Laws | Conduct | Penalty | Redress | Term |
|---|---|---|---|---|---|---|
| 2013 | [American Debt Settlement Solutions, Inc.,and…](https://files.consumerfinance.gov/f/201306_cfpb_finalorder_adss_signed-judgment.pdf) | TSR, CFPA | deceptive marketing, unlawful fees, missing disclosures, other | $15K | $0† | – |
| 2013 | [Dealers’ Financial Services, LLC](https://files.consumerfinance.gov/f/201306_cfpb_consent-order-004.pdf) | CFPA, TILA† | deceptive marketing, missing disclosures†, servicemembers† | – | $3.3M | 5 yr |
| 2013 | [Republic Mortgage Insurance Company](https://files.consumerfinance.gov/f/documents/cfpb_republic-mortgage-insurance-corporation_final-consent-judgment-order_2013-11.pdf) | RESPA† | mortgage origination | $100K | – | – |
| 2014 | [U.S. Bank National Association](https://files.consumerfinance.gov/f/201409_cfpb_consent-order_us-bank.pdf) | CFPA | unlawful fees | $5M | $47.9M | – |
| 2014 | [Lighthouse Title, Inc.](https://files.consumerfinance.gov/f/201409_cfpb_consent-order_lighthouse-title.pdf) | RESPA | mortgage origination† | $200K | – | 5 yr |
| 2014 | [College Education Services; Marcia Elena Varg…](https://files.consumerfinance.gov/f/201510_cfpb_consent-order_the-college-education-services.pdf) | TSR, CFPA, other | deceptive marketing† | $25K | – | – |
| 2015 | [Fort Knox National Company and Military Assis…](https://files.consumerfinance.gov/f/201504_cfpb_regulation-fort-knox-mac-settlement.pdf) | CFPA | unlawful fees, missing disclosures, deceptive marketing, servicemembers† | – | $3.1M† | 5 yr |
| 2015 | [Springstone Financial, LLC](https://files.consumerfinance.gov/f/201508_cfpb_consent-order-springstone-financial-llc.pdf) | CFPA | deceptive marketing | – | $700K† | 5 yr |
| 2015 | [Global Financial Support, Inc. d/b/a Student…](https://files.consumerfinance.gov/f/documents/cfpb_college-financial_amended-final-judgment-and-order_2021-08.pdf) | CFPA, GLBA | deceptive marketing, missing disclosures | $10M | $4.7M | – |
| 2016 | [Toyota Motor Credit Corporation](https://files.consumerfinance.gov/f/201602_cfpb_consent-order-toyota-motor-credit-corporation.pdf) | ECOA | discrimination | – | $19.9M | 3 yr |
| 2016 | [Phoenix Title Loans, LLC](https://files.consumerfinance.gov/f/documents/201703_cfpb_2016-CFPB-0020_Document-027.pdf) | TILA, CFPA | missing disclosures | $40K | – | 5 yr |
| 2017 | [TransUnion Interactive, Inc., TransUnion, LLC…](https://files.consumerfinance.gov/f/documents/201701_cfpb_Transunion-consent-order.pdf) | CFPA | deceptive marketing, unlawful fees | $3M | $13.9M | 5 yr |
| 2017 | [Security National Automotive Acceptance Compa…](https://files.consumerfinance.gov/f/documents/201704_SNAAC-consent-order.pdf) | CFPA | debt collection, servicemembers, other† | $1.2M | $1.2M† | 5 yr |
| 2017 | [Freedom Debt Relief, LLC and Andrew Housser](https://files.consumerfinance.gov/f/documents/cfpb_freedom-debt-relief_stipulated-final-judgment-order_2019-07.pdf) | TSR, CFPA | deceptive marketing, unlawful fees, missing disclosures† | $5M | $20M† | – |
| 2018 | [Wells Fargo Bank, N.A.](https://files.consumerfinance.gov/f/documents/cfpb_wells-fargo-bank-na_consent-order_2018-04.pdf) | CFPA | unlawful fees | $1,000M | – | – |
| 2018 | [Triton Management Group, Inc.](https://files.consumerfinance.gov/f/documents/bcfp_triton-management-group_consent-order_2018-07.pdf) | CFPA, TILA | deceptive marketing, missing disclosures | $1 | $500K† | 5 yr |
| 2018 | [Cash Express, LLC](https://files.consumerfinance.gov/f/documents/bcfp_cash-express-llc_consent-order_2018-10.pdf) | CFPA | debt collection, deceptive marketing, other† | $200K | $32K | 5 yr |
| 2019 | [Enova International, Inc.](https://files.consumerfinance.gov/f/documents/cfpb_enova-international_consent-order_2019-01.pdf) | CFPA | payments and transfers | $3.2M | – | 5 yr |
| 2019 | [Katharine Snyder, Performance Arbitrage Compa…](https://files.consumerfinance.gov/f/documents/cfpb_snyder-et-al_stipulated-final-judgment-and-order_2020-11.pdf) | CFPA, other | deceptive marketing, missing disclosures, debt collection, other | $500 | – | – |
| 2020 | [Candy Kern-Fuller, Howard Sutter III, and Ups…](https://files.consumerfinance.gov/f/documents/cfpb_kern-fuller_final-stipulated-judgment-and-order_2021-02.pdf) | CFPA, other | deceptive marketing, missing disclosures, debt collection | – | $725K† | – |
| 2020 | [Omni Financial of Nevada, Inc.](https://files.consumerfinance.gov/f/documents/cfpb_omni-financial-of-nevada-inc_consent-order_2020-12.pdf) | MLA, EFTA, CFPA | servicemembers, other† | $2.2M | – | 5 yr |
| 2021 | [Douglas MacKinnon, Amy MacKinnon, Mary-Kate M…](https://files.consumerfinance.gov/f/documents/cfpb_mackinnon-et-al-decision-and-order_2024-09.pdf) | FDCPA, other | debt collection, unlawful fees, other | – | – | – |
| 2021 | [3rd Generation, Inc. d/b/a California Auto Fi…](https://files.consumerfinance.gov/f/documents/cfpb_3rd-generation-inc-dba-california-auto-finance_consent-order_2021-05.pdf) | CFPA | unlawful fees, missing disclosures | $50K | $168K† | 5 yr |
| 2022 | [Servicio UniTeller, Inc.](https://files.consumerfinance.gov/f/documents/cfpb_servicio-uniteller-inc_consent-order_2022-12.pdf) | EFTA, CFPA | payments and transfers, missing disclosures | $700K | $30K | 5 yr |
| 2023 | [RMK Financial Corp. d/b/a Majestic Home Loan…](https://files.consumerfinance.gov/f/documents/cfpb_rmk-financial-corp-majestic-home-loan-mhl_consent-order_2023-02.pdf) | CFPA, TILA, MAP | deceptive marketing, missing disclosures | $1M | – | – |
| 2023 | [Portfolio Recovery Associates, LLC](https://files.consumerfinance.gov/f/documents/cfpb_portfolio-recovery-associates_stipulated-final-judgment-order_2023-04.pdf) | CFPA, FCRA, FDCPA | debt collection, credit reporting | $12M | $12.2M | 7 yr |
| 2024 | [Chime Financial, Inc.](https://files.consumerfinance.gov/f/documents/cfpb_chime-financial-inc-consent-order_2024-05.pdf) | CFPA | other | $3.2M | $1.3M | 5 yr |
| 2024 | [Climb Credit, Inc.; Climb Investco, LLC; Clim…](https://files.consumerfinance.gov/f/documents/cfpb_climb-stipulated-final-judgment-and-order_2024-12.pdf) | CFPA, TILA | deceptive marketing | $950K | $6.6M† | – |
| 2025 | [American Honda Finance Corporation](https://files.consumerfinance.gov/f/documents/cfpb_american-honda-finance-corp-consent-order_2025-01.pdf) | FCRA, CFPA | credit reporting | $2.5M | $10.3M | 5 yr |
| 2025 | [Draper & Kramer Mortgage Corporation](https://files.consumerfinance.gov/f/documents/cfpb_draper-and-kramer_consent-order_2025-06.pdf) | ECOA, CFPA | discrimination | $1.5M | – | 5 yr |

## Limits

- The answer key is model-made (above). A person checking a few orders would measure how far to
  trust it.
- Scanned orders are not read until there is OCR.
- Conduct is the weakest field: the kinds overlap (unlawful fees and deceptive marketing often
  describe the same practice).
- The two models take turns on one machine, so a check means loading the second model for a few
  minutes.
