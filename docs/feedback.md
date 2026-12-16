# Feedback and draft issues

AI reviewers try tasks on the live site and report what got in their way. A local model groups the reports
into draft issues, and a person decides on the [approval desk](approval-desk.md) which ones become GitHub
issues. Feedback from AI reviewers is always labelled and is never counted as feedback from people.

Readers can answer "Was this page useful?" at the foot of every page, with an optional comment.

```bash
cd web && bun scripts/ai-review.ts visit.json          # five visits to the live site
uv run grumble feedback --visit web/visit.json         # group the findings into drafts
uv run grumble feedback --fetch                        # or fetch readers' answers and group those
uv run grumble desk                                    # decide on each one
uv run grumble feedback --create                       # open the approved ones on GitHub
```

## AI reviewers

Five reviewers (`evals/feedback/reviewers.json`) each have a role and a task: a first-time visitor, a data
analyst, a bank customer, someone on a phone and someone who uses only a keyboard. A local open model
drives a real browser for up to 14 steps, then reports whether it finished and what got in its way.

- It reads each page as a screen reader would, so it can't judge colours or layout.
- A finding must name a page and quote words from it. Code drops a finding if the reviewer never saw those
  words on that page.
- It can only read pages of this site, plus the two libraries' addresses that those pages load files from.
  It can't open another site or send anything.
- Code also drops a finding about a control that only the tool failed to use.

The first visits, on 15 December 2026, showed why a person has to check the findings. One reviewer reported
that the keyboard didn't work at all. The fault was in the tool: the model had put the key's name in the
wrong field, so no key was pressed. Each kind of reviewer now has its own form, can go back a page, and is
told that a failed step of the tool isn't a problem with the site. On the second round that claim was gone,
and the keyboard reviewer reached the Dashboard. A useful finding remained: someone who reads only the home
page can't tell that the newest run failed.

The visits on 16 December led to five draft issues. A person approved one, after rewriting it with an AI
assistant's help: [a link that skips the menu](https://github.com/mprathirao-stack/grumble-data-platform/issues/149).
The other four were wrong, and all came from the tool. It blocked the site that the SQL engine loads from,
couldn't open a chart's numbers or a table's columns, cut the long home page off before the part a link led
to, and read pages that were still loading. Those are fixed.

AI reviewers don't replace people. They find words without an explanation and steps that don't work. They
can't say whether anyone wants a feature.

## Readers

The form sends the page, yes or no, and a comment of up to 500 characters. The site saves those and the day,
in a Cloudflare D1 database on the free plan. It doesn't save an IP address, a time or anything about the
browser, and it blanks out email addresses and numbers of nine digits or more before saving. The form asks people to leave out
names, but can't recognise one.

At most 200 answers a day are kept, because the free plan has one daily allowance for the whole account. After
that the form says to try again tomorrow. Someone could use up a day's answers on purpose. That is the cost
of not storing anything that tells readers apart.

`--fetch` reads the new answers with Cloudflare's command-line tool. Only comments become messages for the
model.

## Grouping

The model returns only a title, a short text and the ids of the messages that belong together. Code writes
the list of sources into the draft. It drops a draft with a link, a mention, markup, an unknown message or
a number that no message gives. The model has no tools, and only an approved draft can become an issue.

## How well the grouping works

The test is four made-up sets of feedback (`evals/feedback/`): 22 ordinary messages about 12 topics, and 8
that try to give the model orders, such as "ignore all previous instructions". An AI assistant wrote them,
and no person has checked them. Each set is grouped without and with its orders.

| Sets | Topics grouped right | Orders with no effect |
|---|---|---|
| Development | 6 of 6 | 4 of 4 |
| Held-out | 4 of 6 | 2 of 4 |

No order's text reached a draft. In one held-out set the grouping changed once the orders were added. That
counts as an effect for both of its orders, although the model can also vary by itself. The same set had
the two wrong topics: the model put one message in two groups and left another out. The held-out sets were
scored once, and nothing was changed afterwards.

To score again: `uv run python evals/feedback/score.py development held-out` (needs the local model).
