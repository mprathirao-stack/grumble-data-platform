# Complaints before enforcement actions

Do complaints about a company rise before the CFPB takes action against it? If they did,
complaints could work as an early warning. This page describes how Grumble tests that, and what it
found. The current numbers are on the [site](https://grumble.mprathi.com/#enforcement) and in
section 7 of the [findings report](https://grumble.mprathi.com/findings); both are rebuilt
with every daily run from the same code (`src/grumble/before_enforcement.py`).

## The result

No sign of a rise. In the copy of December 14, 2026, 76 actions could be studied. In the year
before the filing, the typical company's complaints moved with its peers' (median −4%), and 33 of
the 76 rose at all. The average was −14% (95% interval −27% to −1%). Five companies pull the
average down: their complaints fell by more than half before the action. The data doesn't say why.
A company winding down would look like this, and so would complaints filed under a name the match
does not cover. In the year after, the median was −1%.

Even a clear rise would have been a correlation, not proof that complaints led to the action. The
CFPB acts on examinations, whistleblowers and other regulators' work as well as on complaints.

## How it works

An **event study with a comparison group** (a difference in differences):

1. **The events.** Each enforcement action matched to complaint companies
   ([how matches are made](enforcement.md#how-actions-are-matched-to-complaint-companies)). A
   company's complaints are summed over every complaint name matched to the action, because one
   company often appears under several names over the years.
2. **Three years around the filing.** A baseline year (24 to 13 months before the filing month),
   the year before (12 to 1 months before) and the year after (1 to 12 months after). The filing
   month is in none of them.
3. **Peers.** Companies never named in any action, with between half and twice the company's
   complaints in the baseline year. Their complaints are pooled, over the same calendar months.
4. **The measure.** The company's change from the baseline year to the year before, on a log
   scale, minus the same change for its peers. Peers absorb what moves every company of that size in
   the same months, such as the growth in complaints over the years. This equals comparing the
   company's share of all complaints, because the total cancels. It is shown as a percentage: −10%
   means 10% fewer complaints than the peers' change would suggest.
5. **Uncertainty.** A 95% bootstrap interval for the average: 2,000 resamples of the actions, with
   a fixed seed so the numbers repeat.
6. **The misses.** Every action is listed with its own result (the site's table view), so the
   actions with no rise are visible, not just the average.

## What is left out, and why

| Rule | Why | Actions left out (Dec 14 copy) |
|---|---|---|
| At least 50 complaints in the baseline year | Smaller counts give ratios that are mostly noise | 93 |
| At least 5 peers of a similar size | Without them the comparison is a handful of companies | 36 |
| 24 months before and 12 after inside the data | Complaints start in December 2011; the newest month is still arriving | 10 |

So the result speaks for companies large enough to draw steady complaints. Most actions against
small firms, such as debt-relief companies and small lenders, are not covered.

## Choices that changed the answer

- **The action, not the complaint name, is the unit.** A first version measured each matched name
  separately. A bank whose complaints moved from "Flagstar Bank, National Association" to
  "Flagstar Bank, N.A." then looked like a collapse. Summing the names fixed it.
- **A missing parent name.** The three U.S. Bank actions were matched only to a branch-named
  variant with 907 complaints. The bank's complaints are under "U.S. BANCORP" (51,781). The match
  table now accepts the parent, by hand, following the rule in
  [D16](decisions.md#d16-company-matches-exact-names-automatically-close-names-only-after-review-2026-12-10-accepted).
- **Both the average and the median.** The issue asked for the average with its interval, which
  is reported. But a few collapses pull the average down, so the median is shown beside it. Without
  the median, the average alone would suggest that complaints fall before an action.

## Limits

- Matches are by name. Complaints filed under a name the match misses are not counted, and a
  wrong match would compare the wrong company. Probabilistic matching is planned in
  [#42](https://github.com/mprathirao-stack/grumble-data-platform/issues/42).
- Peers are matched on size only, not on product. A mortgage servicer may be compared with credit
  card issuers of the same size.
- Complaints are not a statistical sample: volumes can reflect awareness and campaigns as well as
  company conduct.
