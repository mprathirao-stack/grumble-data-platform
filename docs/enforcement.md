# Enforcement actions

Grumble keeps a copy of every public CFPB enforcement action, so complaints about a company can be
read next to the actions taken against it. This page covers where the data comes from, how the
money figures are read, and how actions are matched to complaint companies.

## The source

The CFPB lists its public enforcement actions at
[consumerfinance.gov/enforcement/actions](https://www.consumerfinance.gov/enforcement/actions/):
386 actions from July 2012 to August 2025 in the copy of 10 December 2026. The newest is from
August 2025; the CFPB has filed few actions since early 2025 and has ended many that were open.

`grumble enforcement` reads the index and each action's page, one request every 1.5 seconds
(about 10 minutes in all), once a week in the scheduled run. The site's robots.txt allows these
pages. Each copy keeps the pages exactly as fetched (gzipped) next to the parsed records, so a
parser fix can be re-run with `grumble enforcement --reparse` without fetching again. A copy that
lists fewer than 90% of the actions the last copy had is refused as probably incomplete.

## What each action records

From the page's details:

- the filing date;
- the forum: an administrative proceeding, a civil action in court, or both;
- the court and the docket number;
- the status: pending, post-order, or expired/terminated/dismissed;
- the product categories and links to the documents.

From its text: every dollar amount, what it is for, and the sentence it came from.

## How the amounts are read

A dollar figure is classified by the words right after it, or else right before it:

| Kind | Words that mark it |
|---|---|
| Civil penalty | penalty, fine |
| Redress | redress, restitution, refund, reimbursement, compensation, relief (not "injunctive relief") |
| Disgorgement | disgorge |
| Other | anything else, such as "$1.8 trillion in assets" or "invest $2 million" |

"$3 million in consumer redress" and "a civil money penalty of $2 million" both work. In "penalties
of $64,235 and $100,000", the second amount takes the first one's kind. A page often repeats an
amount (for example when it describes the order and later its termination), so each distinct
amount is counted once. An amount the text calls suspended, usually for inability to pay, is kept
but left out of the totals. "Suspended" usually follows its amount ("$3 million, which is suspended"). In
"a suspended civil penalty of $100,000" it comes first, and marks the amount after it.

These are the amounts **ordered, as the page states them**, not what was collected.

### Corrections

The data test `enforcement_amounts_plausible` fails on any penalty or redress amount above
$3 billion; the largest the CFPB has stated is about $2.7 billion. It caught one error in the
source: Climb Credit's page says "$950,000 million in civil money penalties", where the court's
order says $950,000. Such fixes go in `transform/seeds/enforcement_amount_corrections.csv`, each
with the document that shows the right amount.

A second test, `enforcement_amounts_counted_once`, fails when the same amount is counted under two
actions filed on the same day. The CFPB sometimes announces several companies' orders in one text
and uses it on each action's page. Until December 2026, Grumble gave every company in such a text
all of its amounts: two law firms were shown with a $3 million penalty that was Citibank's, where
their own orders say $15,000 and $65,000. Nine groups of actions, 22 in all, were corrected from
their orders. Two other actions had an amount removed because it was another regulator's penalty or
part of a total already counted. The test can't see an amount that appears under only one action but
belongs to someone else, so the CFPB's page, linked from each action, remains the reference.

## How actions are matched to complaint companies

An action's title names its parties: "TransUnion Rental Screening Solutions, Inc. and Trans Union
LLC", "Flurish, Inc., d/b/a LendUp", and sometimes people. People are never matched. Each company
is reduced to a key (no case, punctuation or legal suffix) and compared with the complaint
companies' keys:

- **The same key** is accepted automatically.
- **A close key** is a candidate. A person accepts or rejects it, with a reason, in
  `transform/seeds/enforcement_company_matches.csv`.

To review new candidates after a fetch, run `uv run grumble match`, fill in `decision` (accept or
reject) and `note` for each row it leaves empty, then commit the file. Earlier decisions are kept,
so a rejected candidate does not come back. The data test on the `decision` column warns while
any candidate is waiting.

The rules used in review:

- **Accept** the same company written differently ("Draper & Kramer Mortgage Corporation" and
  "Draper and Kramer Mortgage Corp."), and the parent or brand that complaints name for the
  company in the action ("JPMorgan Chase Bank, N.A." and "JPMORGAN CHASE & CO.").
- **Reject** a different company with a similar name ("CitiMortgage, Inc." and "Citizen Mortgage
  LLC"), a fragment of a longer name, and anything unclear. A wrong match would put another
  company's complaints next to the action, so an unclear one is left out.

In the copy of 10 December 2026, 215 of the 386 actions match at least one complaint company (177
companies in all). Most of the others were brought against small firms, people, or companies that
consumers rarely complain to the CFPB about.

## Complaints before each action

Whether complaints rise before an action is studied in
[Complaints before enforcement actions](before-enforcement.md).

## Limits

- The money figures come from the page text. An amount stated only in the PDF order is missed.
- Matching uses names. A company that changed its name since the action is matched only if a
  reviewer recognises it.
- The matches were reviewed once, on 10 December 2026; the CSV records each decision and why.
