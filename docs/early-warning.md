# An early-warning signal, backtested

Could a jump in complaints flag a company before the CFPB takes action? This tests the simplest
version of that idea on the past, the way a fraud or risk team would test a rule before using it.
The numbers below are from the warehouse of Dec 14, 2026; the findings report (section 8)
recomputes them every day.

## The signal

A company fires in a month when its share of complaints over the last 3 months is at least twice
its share in the 12 months before. Shares leave out the three credit bureaus, whose growth would
otherwise swamp everyone else. It needs at least 50 complaints in the 3 months and 12 in the 12,
so tiny companies don't fire on noise. An alert is the first month it fires after 12 quiet months.
Code: [`src/grumble/early_warning.py`](../src/grumble/early_warning.py).

## How it was judged

The signal was run month by month from February 2013. Only alerts up to November 2024 are judged,
so that 24 months of outcome are known for each, and only actions with 24 watchable months before
them (185 of them).

- **Hit rate:** the share of actions with an alert for one of their companies in the 24 months
  before the filing, and how far ahead the first one came.
- **Precision:** the share of alerts followed by an action against that company within 24 months.
- **Base rate:** the same share for every company-month big enough to judge, whether it fired or
  not. Precision means nothing without it: big companies get actions more often than small ones.

## Results

| Share rise | Actions with an alert before | Alerts | Followed by an action | Against the base rate (8.8%) |
|---|---|---|---|---|
| 1.5 times | 21 of 185 | 492 | 4.7% | 0.53 times (0.35 to 0.79) |
| 2 times | 5 of 185 | 239 | 2.5% | 0.28 times (0.13 to 0.63) |
| 3 times | 3 of 185 | 138 | 2.9% | 0.33 times (0.12 to 0.86) |

**The signal does not work.** At the main threshold it caught 5 of 185 actions (2.7%; 95%
interval 1.2% to 6.2%), and an alert made an action *less* likely than average. No threshold
beats the base rate, so this is not a tuning problem. Hand checks: PayPal's share rose 7.7 times
in late 2013, about 20 months before its 2015 action (a hit); Wells Fargo's never rose more than
1.1 times in the 24 months before its 2016 action (a miss).

This agrees with the [before-enforcement study](before-enforcement.md), which found no rise in the
year before a typical action.

## What was left out, and why

The issue asked for an early-warning *list*: the companies whose signal is on this month. It is not
published (decision D26). The backtest shows the signal does not foreshadow actions, so a list of
named companies under an "early warning" heading would suggest a forecast the data refutes. The
company pages already show anyone's monthly complaints and share.

## Limits

- One simple rule. Other signals (complaint topics, untimely responses, a company's peers) might do
  better; this shows the obvious one fails, and gives a fair test to beat.
- Actions are matched to complaint companies by name, so an action whose company the match misses
  counts as missed.
- In 2013 and 2014 the CFPB was still adding products; a new product can make a share jump with no
  change in how a company behaves.
- The intervals measure chance only; complaints are not a sample.
