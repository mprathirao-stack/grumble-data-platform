# Weekly review

Every Monday's daily run writes a review of the week that just ended, on
[grumble.mprathi.com/reviews](https://grumble.mprathi.com/reviews). Code works out the facts, a local
open model writes the sentences, and code checks them. The review is published without a person
reading it first, so the checks decide whether it goes out.

## How it works

1. **Facts.** `src/grumble/review.py` turns the run history, the metrics in the semantic layer and the
   enforcement actions into sentences such as "6 of 6 pipeline runs succeeded". Each has an id and a
   link to the page that shows the same thing.
2. **Main point.** Code picks it, in this order: data that is out of date, a failed run, a day with no
   run, an unusual number of complaints, a new enforcement action, then the complaint count.
3. **Draft.** The model gets only the facts and the main point. It writes a headline, two to four other
   points and one or two things to check next week, and names the facts behind each sentence.
4. **Checks.** Every number must be in the facts its sentence cites. A sentence can't say "rose" when its
   facts say "fell". The headline must cite the main point. The model gets three tries, then the review
   is held back: the page says so and shows the scorecard and facts, which come from code.

Complaints reach the CFPB's file late, so the review doesn't compare last week's counts. It uses the
newest week that is at least 21 days old, when counts are 98% to 100% complete
([forecast](forecast.md)), and names its dates. A count is unusual when it is more than 20% away from the
average of the 12 weeks before. That limit is a judgement, not a statistical test.

The `review` step runs after `incident`, also when a run has failed. If no model answers, or
the newest run failed before its data passed the tests, the week waits for the next run. A week in which
nothing ran is reviewed too, once runs start again. Each review is one file in `data/reviews/`.

## Corrections

A published review is not rewritten. To add a correction to it:

```bash
uv run grumble review --correct 2026-12-07 "What was wrong, and the right answer."
```

## How well it works

The test is 24 made-up weeks with planted problems (`evals/reviews/`): failed runs, missing runs, stale
data, unusual counts, enforcement actions and quiet weeks. An AI assistant wrote them, and no person has
checked them. A headline counts as right when it contains the words its main point calls for; in runs 1 and 2, when the model
chose the right main point.

| Run | Main point chosen by | Development weeks: right headline | Held-out weeks: right headline | Held back |
|---|---|---|---|---|
| 1 | model | 8 of 8 | not scored | 0 of 8 |
| 2 | model | 7 of 8 | 6 of 8 | 3 of 16 |
| 3 | code | 16 of 16 | not scored | 0 of 16 |
| 4 | code | 16 of 16 | 8 of 8 | 1 of 24 |

In runs 1 and 2 the model was given the order and chose the main point itself. It missed two unusual
weeks and a missing run, and gave different answers to the same development week in the two runs. A fixed
order doesn't need a model, so code now applies it. The held-out weeks had been seen by then, so they
joined the development set and eight new ones were written. One of the new ones had the wrong expected
answer (a failure on the last day also leaves the data out of date); it was corrected before any of the
eight were scored.

From run 3 on, the score says whether the model writes about the point it is given. It doesn't measure
whether the order itself is right, or whether the sentences are useful to a reader.

The one review held back in run 4 was about two days with no run. A sentence used the number 2, which no
fact states, so the page for that week would show only the scorecard and facts.

The checks have limits. A number can be in the cited facts and still be used for the wrong thing, and a
sentence without numbers is checked only for direction.

To score again: `uv run python evals/reviews/score.py development held-out` (needs the local model).
