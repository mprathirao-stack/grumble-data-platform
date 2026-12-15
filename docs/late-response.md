# Predicting late responses

A company has 15 days to answer a complaint, and the CFPB records whether it did. About 1 complaint
in 200 gets a late answer. This model estimates, when the CFPB sends a complaint to a company, how
likely the answer is to be late. The code is in
[`src/grumble/late_response.py`](../src/grumble/late_response.py); run it with
`uv run grumble late-response`; each run is logged to MLflow and registered as a new model version.
The [model card](model-card.md) sums it up on one page.

## What it may use

Only what is known when the complaint is sent: the company, the product and sub-product, the issue
and sub-issue, the state, how it was submitted, the older-American and servicemember tags, the days
until it was sent, the weekday, and **the company's late rate over the three months ending two
months before**. Those months' outcomes are all known by then, because an answer is late or not
after 15 days.

Nothing recorded later is an input: not the company's response, the relief, or whether the
complaint is still open. Complaints still in progress are left out altogether, because the CFPB
marks every one of them as on time until it closes.

## How it was tested

Periods are whole months, counted back from the newest month whose outcomes are final (under 1% of
its complaints still in progress):

| Period | Months (December 2026 run) | Used for |
|---|---|---|
| Training | Oct 2025 to Jan 2026 | Fitting while choosing the number of trees |
| Validation | Feb to May 2026 | Choosing the number of trees, and comparing every design choice |
| Test | Jun to Sep 2026 | The final score, once; the model is retrained on the validation months first |

**The baseline** is the simplest rule using the same information: a complaint's risk is its
company's recent late rate. The model has to beat it.

Late answers are rare, so accuracy says nothing (answering "on time" for every complaint is 99.5%
right). The scores used are:

- **average precision**: how well the riskiest-ranked complaints are the late ones, across all
  cut-offs (0.005 for a random order, 1 for a perfect one);
- **Brier score**: the average squared gap between the predicted probability and what happened,
  lower is better;
- **late answers caught in the riskiest 1%**;
- **reliability**: complaints grouped by predicted risk, the average prediction beside the actual
  late rate.

## What was tried

These comparisons were made while building it, with fixed periods a month earlier than the table
above: training on 2025, validation January to April 2026, test May to August 2026. One prototype
was looked at on those test months: LightGBM trained on all of 2025 scored 0.59 there, below the
baseline's 0.62. After that every choice was compared on validation only. Average precision on
validation:

| Version | Validation |
|---|---|
| Baseline: the company's late rate over the training year | 0.64 |
| **Baseline: the company's recent late rate** | **0.72** |
| LightGBM on 2025, company as a category | 0.60 to 0.62 |
| ... plus the recent late rate | 0.60 to 0.68 |
| ... without the company itself | 0.55 to 0.57 |
| ... stopping on average precision instead of log-loss | 0.74 |
| **... trained on the four months before only** | **0.81** |

Late answers come in episodes, a company falling behind for some months, so a model trained on the
latest months and fed the company's recent rate does far better than one trained on a whole year.
That last recipe was then fixed and scored once on the test months.

## Results

On the test months, June to September 2026: 2,586,769 complaints, 10,898 of them late.

| | Model | Baseline (recent rate) |
|---|---|---|
| Average precision | **0.818** | 0.739 |
| Brier score | **0.00157** | 0.00202 |
| Late answers caught in the riskiest 1% | **93%** | 88% |
| Share of the riskiest 1% that were late | 39% | 37% |

Reliability, by predicted risk:

| Predicted risk | Model: complaints | Model: predicted, actual | Baseline: complaints | Baseline: predicted, actual |
|---|---|---|---|---|
| 0.5% to 2% | about 35,000 | 1.0%, 1.2% | about 31,000 | 1.0%, 3.0% |
| 2% to 5% | about 12,000 | 3.2%, 3.8% | about 6,000 | 3.2%, 14.6% |
| 5% to 20% | about 8,000 | 9.3%, 12.4% | about 10,000 | 8.2%, 17.5% |
| 20% to 50% | about 2,000 | 35%, 40% | about 2,700 | 31%, 57% |
| 50% and over | about 10,000 | 88%, 78% | about 6,000 | 79%, 87% |

Below 0.5% predicted risk are about 2.5 million complaints with almost no late answers, in both.

The model's probabilities are close to what happened through the middle bands; the baseline's are
several times too low there. At the top the model is too confident (88% predicted, 78% actual).

The company's recent late rate carries 84% of the model's gain, the number of its recent complaints
10%, and the company itself 5%; the complaint's own details add little.

## Limits

- **It predicts the company, mostly.** A complaint's own details barely matter; whether an answer is
  late is about which company it goes to and whether that company is behind.
- **New episodes are missed at first.** The recent rate is two months old, so the first weeks of a
  company falling behind look normal.
- **Overconfident at the top.** Above 50% predicted risk, 78% were late, not 88%. Calibrating on a
  held-out month would fix it; the daily scoring ([#60](https://github.com/mprathirao-stack/grumble-data-platform/issues/60))
  is the place to add it.
- **Retraining is part of the recipe.** It was tested as retrained on the four months before; a
  model left unchanged for longer would do worse.
- **Recent complaints have no outcome yet**, so the test months end about three months before today.
