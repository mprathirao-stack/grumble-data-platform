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

- Only companies with a matched enforcement action get a page; a company the match missed has none.
- Complaints filed under a name the match missed are not counted.
- Complaint counts reflect who chooses to complain and how the CFPB routes complaints, not how a
  company treats consumers overall.
- Almost every company answers nearly all complaints on time, so that chart says little except for
  the few that don't.
