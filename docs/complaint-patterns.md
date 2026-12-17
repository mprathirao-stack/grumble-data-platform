# What people complain about

The [complaints page](https://grumble.mprathi.com/complaints) lists the most common kinds of complaint in
plain English ([requirements](prds/158.md)). A kind is one product with one CFPB issue and sub-issue, the
labels a consumer picks when complaining.

## What is listed

- 20 kinds outside credit reporting: the most common one for each product, then the next most common
  overall. By count alone, the list would have nothing on mortgages, student loans or car loans.
- The 5 most common kinds in credit reporting, in a list of their own.
- The last 12 full months. A month is full once it ended at least 21 days before the newest complaint,
  because recent complaints are still being published.

Each kind shows its count, its count by month, and the share of closed complaints that ended in relief.
Labels are never joined: if the CFPB renames one, the new label is a new kind. The daily run rebuilds the
list (`src/grumble/patterns.py`).

The plain-English names are written by hand in `NAMES`. A kind without one shows the CFPB's label.

## The examples

Nothing on the page quotes a real complaint.

**Made-up examples** are written by a local open model, which sees only the product, the issue and the
sub-issue:

```bash
uv run grumble examples   # drafts one for every kind without one
uv run grumble desk       # a person approves, changes or sends back each
```

A draft is written again if it names a company, says how common something is, or runs over 70 words. The
page shows only approved text. Publishing checks for company names once more, because an edit on the desk
could have added one. The check knows the companies in the data and a short list of brands, so a person
still has to read each example.

**CFPB actions on a similar subject** are real enforcement actions on a similar subject, described by what the CFPB found or alleged and paired by hand in `CASES` after reading
the CFPB's summary. The date, the link and whether the action is still open come from the enforcement data.
A kind with no close match has none. No company is named on the page: a case shows what the problem can look like, and the link leads to the CFPB's own page; it is not one of the
complaints counted.

## Limits

- A complaint is one person's account, not a finding, and the label is the consumer's choice.
- The labels are broad. An example shows one way a label can happen, not the usual way.
