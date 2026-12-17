# Fair comparisons

Raw complaint counts mostly rank states and banks by how big they are. The site's "Fair
comparisons" section scales them to size with two more public sources:

- **States per 100,000 people**, for the newest year with a Census Bureau estimate, on a tile map
  (one square per state, roughly where it lies, so small states are as visible as large ones). A
  switch shows the rate with and without the three credit bureaus; with them, high numbers
  of credit bureau complaints in a few states hide the differences elsewhere.
- **The 25 largest banks per $1 billion of deposits**, over the last 12 full months of complaints,
  against each bank's deposits in the FDIC's newest quarterly figures.

## The two sources

| Source | What | How often | Command |
|---|---|---|---|
| FDIC BankFind API | Every active FDIC-insured bank: deposits, holding company | Weekly copy; banks report quarterly | `grumble fdic --every-days 7` |
| Census Bureau population estimates | Each state's population on July 1 of each year since 2020 | Checked daily; a new year comes out each December | `grumble census` |

Both are US government data in the public domain. They load like the enforcement actions: a dated
copy is kept in the lake (`bronze/fdic/`, `bronze/census/`), the newest copy is loaded into the
warehouse (`bronze_fdic`, `bronze_census`), and dbt builds `stg_bank_deposits`,
`stg_state_population` and `agg_state_year` from it, with tests. A fetch much smaller than the
last copy, or a Census page that isn't the expected CSV, fails instead of being saved. Both
sources are optional: until the first fetch, the models are empty and the site says so.

## Matching banks to complaint names

Complaints name the company people know ("JPMORGAN CHASE & CO."), the FDIC lists bank charters and
their holding companies ("JPMORGAN CHASE&CO"). Banks are grouped under their holding company, so
a group's deposits include all its banks, and a complaint name belongs to a group when:

1. after the enforcement matcher's clean-up (case, punctuation and legal suffixes removed, a
   trailing "THE" dropped, and the FDIC's abbreviations such as BCORP and FINL spelled out) it
   equals the holding company's name or one of its banks' names; or
2. a reviewed alias links them ([bank_name_aliases.csv](../transform/seeds/bank_name_aliases.csv)):
   five rows, for names no rule can link, such as "FIFTH THIRD FINANCIAL CORPORATION" and
   "FIFTH THIRD BCORP", each with its reason.

A cleaned-up name that fits several groups (there are several "First Citizens" banks) goes to the
biggest only when it has ten times the deposits of the next; otherwise it is left out. Only banks
with at least $10 billion of deposits and 100 matched complaints in the 12 months are shown;
fewer matched complaints usually mean the complaints are filed under a name the match misses.

## Limits

- **Deposits are a rough measure of size.** Banks with the same deposits can serve very different
  customers and products; a bank that mostly issues credit cards has few deposits for its size as
  a lender.
- **Only the largest banks.** The CFPB handles complaints about banks with more than $10 billion in
  assets; smaller banks' complaints go mostly to other regulators, so their rates would be too low to compare.
- **Names can be missed.** Complaints filed under a name neither rule links are not counted, which
  makes a bank's rate too low.
- **The state is the one the consumer gave**, and population estimates are for July 1; a year of
  complaints is set against one day's population.
- **Complaints are not a sample** (see [about the data](about-the-data.md)); a high rate shows where
  people complain, not how companies behave.
