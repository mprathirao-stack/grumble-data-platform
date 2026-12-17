# Companies grouped by their complaints

Which companies get the same kind of complaints, and answer them the same way? This groups the
557 companies with at least 500 complaints (99% of all complaints) by three mixes, each a set of
shares:

- **products:** the share of the company's complaints in each product family;
- **issues:** the share with each of the 13 issues that make up at least 0.5% of all complaints,
  the rest as "Other issues";
- **responses:** how its closed complaints were closed: with an explanation, with non-monetary
  relief, with monetary relief, untimely, or otherwise.

The code is in [`src/grumble/segments.py`](../src/grumble/segments.py); run it with
`uv run grumble segments`. It writes each company's group and the descriptions below to the data
folder's `segments/`. It is not part of the daily run.

## How the groups were made

The shares are square-rooted, so small shares still count: a 1% share and a 4% share are as far
apart as 25% and 36%. Each block is then scaled to the same total spread, so products, issues and
responses weigh the same, whatever their number of columns. k-means groups the companies.

**How many groups.** For each number of groups from 3 to 10, the companies were resampled with
replacement 20 times and grouped again. Each new grouping was compared with the one from all
companies by the adjusted Rand index: 1 means the same grouping, 0 means no better than chance.
The code picks the number with the most stable grouping. Silhouette shows how much closer
companies are to their own group than to the next; higher is better.

| Groups | Stability (mean) | Stability (lowest) | Silhouette | Sizes |
|---|---|---|---|---|
| 3 | 0.75 | 0.39 | 0.27 | 226, 180, 151 |
| 4 | 0.87 | 0.45 | 0.29 | 182, 170, 154, 51 |
| **5** | **0.96** | **0.84** | 0.33 | 181, 161, 106, 58, 51 |
| 6 | 0.93 | 0.84 | 0.34 | the same five, plus 3 companies |
| 7 | 0.88 | 0.78 | 0.34 | |
| 8 | 0.86 | 0.77 | 0.34 | |
| 9 | 0.84 | 0.66 | 0.34 | |
| 10 | 0.82 | 0.63 | 0.34 | |

Five groups come back almost unchanged however the companies are resampled. A sixth group splits
off only three companies, and silhouette barely moves past five. The CFPB marks nearly every closed
complaint in those three entries as untimely: Mobiloans, IPAC'S and "Servicer under contract with Federal Student Aid". A silhouette of 0.33 means the groups overlap: many companies
sit between two of them.

## The five groups

The names were given by reading each group's mixes and the companies with the most complaints. Averages count each
company once, however many complaints it has.

| Group | Companies | Products | Responses | Companies with the most complaints |
|---|---|---|---|---|
| **Collection agencies that close with an explanation** | 181 | Debt collection 84%, credit reporting 14% | Explanation 97% | CCS Financial Services, I.C. System, National Credit Systems, Transworld Systems |
| **Consumer lenders, loan servicers and data firms** | 161 | Credit reporting 40%, debt collection 20%, payday and personal loans 15%, vehicle loans 12% | Explanation 95% | Experian, LexisNexis, Navient, Early Warning Services, Ally, MOHELA, Nelnet |
| **Banks, card issuers and payment apps** | 106 | Bank accounts 35%, money transfers 15%, credit cards 15% | Explanation 84%, **monetary relief 9%**, non-monetary relief 5% | Bank of America, JPMorgan Chase, Capital One, Wells Fargo, Citibank, Synchrony, Block |
| **Mortgage servicers and lenders** | 58 | Mortgage 86% | Explanation 95% | Ocwen, Shellpoint, Nationstar, Select Portfolio Servicing, Mr. Cooper, Freedom Mortgage, Rocket Mortgage |
| **Debt buyers, and two credit bureaus, that often give non-monetary relief** | 51 | Debt collection 74%, credit reporting 22% | Explanation 53%, **non-monetary relief 40%**, untimely 6% | TransUnion, Equifax, Resurgent Capital Services, Encore Capital, Portfolio Recovery Associates, CBC Companies |

The most common issues follow the products:
- **Collectors:** "attempts to collect debt not owed" and "written notification about debt".
- **Lenders and data firms:** incorrect or improper use of a credit report.
- **Banks:** "managing an account".
- **Mortgage servicers:** trouble during the payment process, and modification and foreclosure.

**What stands out.**
- **Response style splits companies as much as product does.** Collection agencies fall into two
  groups that differ mainly in how complaints are closed: 97% with an explanation, against 40%
  with non-monetary relief (such as correcting a report or stopping collection) and 6% untimely.
  The large debt buyers are in the second group.
- **The three credit bureaus are split.** TransUnion and Equifax gave non-monetary relief on 57% and
  46% of their closed complaints. Experian gave it on 15%, and lands with the lenders and data firms.
  Their products are the same (about 98% credit reporting each).
- **Monetary relief is most common in the bank group.** It is 9% there, where a disputed charge or
  fee can be refunded, and 2% or less in every other group.

## Limits

- **Groups overlap.** The silhouette of 0.33 means many companies are close to a second group;
  a company's group is its nearest, not a firm category.
- **All-time profiles.** A company's mix covers every complaint since 2011, so a company that
  changed is described by its average.
- **Issue names changed.** The CFPB renamed many issues in 2017. Issues under 0.5% of complaints,
  which include many old names, are pooled as "Other issues", but the split between old and new
  names can still pull companies by era.
- **A choice of weights.** Products, issues and responses weigh the same by design; weighting
  differently would give other groups.
- **Descriptive only.** A group says how a company's complaints look, not whether it treats
  people well: a company that closes most complaints with an explanation may be right to.
