# Model card: late-response risk

A short record of what the late-response model is for, what it was trained on, how well it does
against the simplest rule, and where it fails. The full write-up, with everything that was tried, is
in [late-response.md](late-response.md); the code is
[`src/grumble/late_response.py`](../src/grumble/late_response.py).

| | |
|---|---|
| Model | LightGBM gradient-boosted trees, binary classification |
| Predicts | The chance a company answers a complaint late (after 15 days) |
| When | At the moment the CFPB sends the complaint to the company |
| Registered as | `late-response` in the MLflow registry, a new version every training run |
| Version described here | The December 2026 run: trained on February to May 2026, tested on June to September 2026 |
| Issue | [#40](https://github.com/mprathirao-stack/grumble-data-platform/issues/40) (model), [#59](https://github.com/mprathirao-stack/grumble-data-platform/issues/59) (this card and the tracking) |

## What it is for

To rank incoming complaints by how likely their answer is to be late, so the riskiest can be watched
first. Each complaint also gets a probability meant to be taken at face value: of complaints given
10%, about 1 in 10 should be late.

**Not for:** judging a company's conduct (a late answer is a missed deadline, not proof of harm),
anything about the person who complained, or complaints older than its recent training months.

## Data

Public CFPB consumer complaints, from the project's own warehouse (`gold.fct_complaints`). Each run
records which data it saw: the lake commit and CFPB release behind the warehouse, its newest
complaint date and its number of complaints.

- **One row** is one complaint whose outcome is final.
- **Left out:** complaints still in progress, because the CFPB marks every open complaint as on time
  until it closes.
- **Label:** the CFPB's on-time flag, reversed. About 1 complaint in 200 is late.
- **Periods:** whole months counted back from the newest month whose outcomes are final (under 1%
  still in progress). Four months to choose the number of trees, the next four to check that choice
  (validation), the next four for the test. The model that is tested is retrained on the four
  months just before the test.

## Inputs

Only what is known when the complaint is sent: company, product family, product, sub-product, issue,
sub-issue, state, how it was submitted, the older-American and servicemember tags, the days until it
was sent, the weekday, and the company's late rate over the three months ending two months before
(pulled toward the overall rate when the company had few complaints), with that number of
complaints.

Nothing recorded later is an input: not the company's response, the relief, or a dispute. The ZIP
code is not used, and there is no consumer narrative (Grumble never stores them).

## How it is scored

Against a baseline that uses the same information in the simplest way: a complaint's risk is its
company's recent late rate. Late answers are rare, so accuracy is no use. The scores are:

- **average precision**: how well the riskiest-ranked complaints are the late ones (about 0.005 for
  a random order, 1 for a perfect one);
- **Brier score**: the average squared gap between the predicted chance and what happened;
- **late answers among the riskiest 1%**.

## Results

Test months June to September 2026: 2,586,769 complaints, 10,898 of them late. These months were not
used to choose anything, except for one early look described under "Caveats".

| | Model | Baseline |
|---|---|---|
| Average precision | **0.818** | 0.739 |
| Brier score (lower is better) | **0.00157** | 0.00202 |
| Late answers among the riskiest 1% | **93%** | 88% |
| Share of the riskiest 1% that were late | 39% | 37% |

Predicted against actual, by band of predicted risk:

| Predicted risk | Complaints | Predicted | Actual |
|---|---|---|---|
| 0.5% to 2% | about 35,000 | 1.0% | 1.2% |
| 2% to 5% | about 12,000 | 3.2% | 3.8% |
| 5% to 20% | about 8,000 | 9.3% | 12.4% |
| 20% to 50% | about 2,000 | 35% | 40% |
| 50% and over | about 10,000 | 88% | 78% |

The company's recent late rate carries 84% of the model's gain, its number of recent complaints 10%,
and the company itself 5%.

## Limits

- **It mostly predicts the company.** A complaint's own details add little. Two complaints to the
  same company in the same month get nearly the same risk.
- **It misses the start of a new episode.** The recent rate is two months old, so the first weeks of
  a rise in a company's late rate look normal.
- **It is too confident at the top.** Above 50% it predicts 88% on average and 78% were late. In
  daily use its probabilities pass through a correction fitted on the test months. Checked on a
  held-out month, the correction brought the top band to 79% predicted against 74% actual, but
  made the 5% to 20% band worse ([scoring every day](late-response.md#scoring-every-day)).
- **It must be retrained.** It was tested as retrained on the four months just before; a version
  left unchanged for longer will do worse as companies' late rates change.
- **Outcomes arrive late.** The newest test month ends about three months before the run, so the
  scores describe the model of a quarter ago.

## Caveats

- **One early look at the test months.** While building it, the first prototype's score on the test
  months of the time was looked at once (0.59, below the baseline's 0.62). Every later choice was
  compared on validation only, and the recipe was then scored once on a test period a month later.
- **On time means answered, not fixed.** The CFPB's flag records whether the company responded
  within 15 days, not whether the problem was solved.
- **State is an input.** It adds little, but a model that uses where a complaint came from should be
  checked before any use that could treat people differently by place.

## In use

The daily run scores the last 30 days of complaints with the newest registered version, and trains
a new one when a newer month's outcomes are final
([#60](https://github.com/mprathirao-stack/grumble-data-platform/issues/60)). A drift check
compares each input, and the risks, with what the model was built on, and warns when one moves
(PSI over 0.25). The scores are kept in the data folder, not published.

## Tracking and reproducing it

Every run of `uv run grumble late-response` is logged to MLflow in the data folder's
`models/mlflow.db`. The log records the data version and the git commit, every setting, the
validation score, the test scores beside the baseline's, and the full result. The trees (`model.txt`), the category
codes (`encoder.json`), the calibration and the drift reference are saved with the run and registered as a new version of `late-response`;
the logged files give the same predictions as the model that was scored (a test checks this).
Training is deterministic: the same data and code give the same model.

Browse the log with:

```
uv run mlflow ui --backend-store-uri sqlite:///data-dev/models/mlflow.db
```
