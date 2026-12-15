# Forecasting daily complaints

The overview's [forecast section](https://grumble.mprathi.com/#forecast) forecasts complaints per
filing day for four weeks, and shows how well that forecast did when tested against the simplest
rule there is: each day will be like the same weekday a week before. The code is in
[`src/grumble/forecast.py`](../src/grumble/forecast.py); the daily counts come from the semantic
layer's `complaints` metric, so they match the rest of the site.

## Which days are complete

Complaints reach the data days or weeks after they are filed, so the count for a recent day keeps
growing. The complaint history keeps four snapshots of the data, so the count each one had for a day
can be compared with today's:

| Days after filing | 7 | 10 | 14 | 21 | 30 |
|---|---|---|---|---|---|
| Share of today's count, Dec 2025 snapshot | 84% | 92% | 90% | 98% | 99% |
| Share of today's count, Aug 2026 snapshot | 91% | 92% | 98% | 99% | 99% |
| Share of today's count, Oct 2026 snapshot | 79% | 90% | 96% | 100% | 100% |

A day is treated as complete 21 days after filing. The forecast starts the day after the last
complete day: its first three weeks estimate where the still-filling days will end up, and the
fourth looks ahead. The site's "still arriving" shading on the latest days uses the same 21 days.

## How it was tested

Three candidates, all from [statsforecast](https://github.com/Nixtla/statsforecast) (Apache 2.0):

- **the baseline**, the same weekday a week before (seasonal naive);
- **AutoETS**, exponential smoothing with a weekly pattern;
- **MSTL**, which takes out the weekly and yearly patterns and forecasts the rest with exponential
  smoothing.

Each is trained on complete days from January 2023, and tested as it would have been used: a
forecast from each of 26 weekly starting points, each scored on the 28 days after it. The model is
chosen on the half-year before the most recent one, and then scored on the most recent half-year,
which plays no part in the choice. The error is the total miss over the total volume (weighted
absolute percentage error), so a quiet Sunday doesn't weigh as much as a busy Tuesday.

## Results

On the full data as of December 14, 2026, with days complete through November 23.

Choosing (scored on mid-October 2025 to early May 2026): MSTL had the smallest error, 8.5%, against
9.0% for AutoETS and 9.4% for the baseline, so MSTL was chosen.

Testing (scored on May 5 to November 23, 2026):

| | MSTL (chosen) | Same weekday last week |
|---|---|---|
| Error, all days | 5.4% | 5.4% |
| Error, 1 day ahead | 3.4% | 4.1% |
| Error, 7 days ahead | 4.3% | 4.9% |
| Error, 28 days ahead | 7.0% | 6.7% |
| Average miss, complaints a day | 1,167 | 1,173 |
| Actual days inside the 80% range | 86% | 93% |

Overall the forecast ties the baseline. It is better for the next week or so, worse four weeks out,
and its 80% range held 86% of actual days, close to what it claims. The site shows these numbers
from each day's run, so they move as new days are added.

One thing this is not: a choice made after looking at the test. AutoETS scored better than MSTL on
the test half-year, but picking it for that reason would make the test meaningless; the protocol
picks on the half-year before, and the result is reported as it came out.

## Limits

- **Holidays are not modelled.** A forecast for Thanksgiving or Christmas is too high. A list of
  federal holidays as an input would be the next improvement.
- **Sudden shifts aren't foreseen.** Weekly volume rose about 15% in the week of October 19, 2026,
  and every model, the baseline included, forecast too low for about a week.
- **One series.** This forecasts all complaints together, not per product or company.
- **The 21-day rule comes from four snapshots.** As the history grows, the completeness check can be
  rerun with more of them.
