# Company pages

Each company named in a CFPB enforcement action that also appears in the complaint data has a page
at `/companies/<name>`. It shows three measures by month on one time axis, with a dashed line at the
month of each action, and a table of the actions with their penalties and redress:

- **Complaints per month**, summed over every name the company files under.
- **Share of all complaints** that month, so growth in complaints overall doesn't look like a
  problem at one company.
- **Responses on time**: of the complaints that have a response, the share the company answered
  within the CFPB's 15 days.

The list at `/companies` has every company, most complaints first, with a filter by name.

## The written summary

Above the charts, each page has two or three sentences for readers who don't read charts, such as:

> Conduent Incorporated has received 2,462 complaints through November 2026, starting in April
> 2016, with the busiest month being May 2020 at 146 complaints. The last 12 months saw 449
> complaints, up from 221 in the prior 12 months. Over the whole period, the CFPB marked 59% of its
> answers as on time. It was named in 2 CFPB enforcement actions, filed from November 2017 to May
> 2019. The CFPB now lists both of them as expired, terminated or dismissed.

A local open model writes the sentences about complaints (`grumble summaries`, `src/grumble/summaries.py`). It sees nothing but
that company's **facts**, taken from its page and already formatted:
- complaints in total, and the first, last and busiest months;
- the last 12 months against the 12 before.

The sentences about timely answers and enforcement actions are written by code. The on-time rate covers the
whole period; a model once put it beside the last 12 months' count, which a check on numbers alone can't see.
The enforcement sentences come from the CFPB's list. They give the
number of actions, when they were filed and how many the CFPB now lists as closed. They leave out
amounts, because an action can name several companies and the amounts may be another one's to pay.

The facts stop at the last complete month, so they change once a month, and a summary is written
again only when its facts change.

**Every number is checked.** Each number in the text, in figures or in words ("two actions"), must
be one of the facts, in any of the forms a fact may take ($1,500,000 or $1.5 million, 97% or 97
percent). A summary that fails is written again, at most three times, and otherwise left out. The
site build checks again: a summary is shown only while its facts are still the page's facts. A
shown summary with a number that isn't one of them fails the build.

The page labels it as written by a local AI model from the page's numbers, and repeats the site's
caveat that a complaint is one person's account, not a finding about the company. In the first full run, 170
of 172 summaries passed the check; the other two companies have no summary.

The check covers numbers only. A summary could still order facts in a misleading way, or say
"up" where the numbers went down. The prompt forbids causes, judgements and predictions, and the
summaries read so far keep to that, but nothing checks it automatically.

## How names become companies

The complaint data names a company in many ways ("Flagstar Bank, N.A." and "Flagstar Bank,
National Association"). The [enforcement match](enforcement.md) already links complaint names to the
parties named in each action. A company is every complaint name matched to the same party, compared
after the matcher's clean-up (case, punctuation and legal suffixes removed), across all actions.
Names matched only to different parties of one action stay apart: co-defendants are not one company.
The page is named after the name with the most complaints. A decision on this is
[D23](decisions.md).

## How the data gets there

`agg_company_month` (dbt) counts complaints, responses and timely responses per company name and
month; a test checks that the counts nest. The publish step (`src/grumble/companies.py`) groups the
names, leaves out the newest month (it is still arriving) and writes `companies/index.json` and one
small file per company (the largest is under 20 kB), each checked against a contract made from the
site's schema. A page loads only its own file, so the home page's data stays the same size.

## Limits

- A summary is checked for its numbers, not for its wording.

- Only companies with a matched enforcement action get a page; a company the match missed has none.
- Complaints filed under a name the match missed are not counted.
- Complaint counts reflect who chooses to complain and how the CFPB routes complaints, and are not a
  measure of its conduct.
- Almost every company answers nearly all complaints on time, so that chart says little except for
  the few that don't.
