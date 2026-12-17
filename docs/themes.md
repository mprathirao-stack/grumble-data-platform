# Themes in the enforcement actions

What kinds of conduct do the CFPB's enforcement actions describe, and how has that changed? Each of the 386
enforcement actions with a summary on the CFPB's site gets one of twelve themes, plus "conduct
not described" for summaries that don't say what the CFPB found or alleged, and a second theme, since many
actions involve two. The code is in [`src/grumble/themes.py`](../src/grumble/themes.py); run it
with `uv run grumble themes`. It writes each action's themes and the counts below to the data
folder's `themes/`. It is not part of the daily run.

## How each action gets a theme

1. **Keep only the conduct.** A summary also covers the procedure (lawsuit, consent order,
   judgment), the laws, the money and the company's details. The code keeps the sentences that
   say what was found or alleged (at most four), or the whole summary when none do, and drops
   sentences about an order being ended. It then removes the company's name, amounts, numbers,
   law names and stock phrases such as "the Bureau found that".
2. **Embed it.** The same small open model as the [order search](order-search.md) (bge-small-en-v1.5,
   MIT, run on the CPU) turns each text into a vector.
3. **Compare it with the codebook.** Each theme is a one-sentence description of a kind of conduct
   (in the code, `CODEBOOK`). An action gets the theme whose description is most similar, and the
   next most similar as its second theme.

### Why a codebook and not clusters

The first attempt grouped the actions without guidance, by k-means on the embeddings, the method
used for [the company groups](segments.md). It found writing style more than conduct:

- Up to about 2017 the summaries read like press releases ("The CFPB took action against ...");
  later ones read like orders ("The Bureau found that ..."). Even after the cleaning above, one
  group always held mostly early actions: 84% to 86% filed up to 2017 for 5 to 8 groups, against
  52% of all actions.
- No number of groups was stable. The best, 7, came back with an adjusted Rand index of 0.69 on
  average under resampling (lowest 0.48), against 0.96 for the company groups. Silhouette stayed
  near 0.2.

The code still runs this check and saves it (`unguided` in `themes.json`), so a later change to
the cleaning can be compared. A codebook makes each theme mean one thing, and makes a wrong
assignment easy to see and fix.

## How well it works

**Read and judged.** The codebook was revised once, after reading 60 random actions (33 had the
right first theme with the first codebook). Then 60 other actions were drawn and judged by reading
each summary. The verdicts are in [`evals/themes/checked.csv`](../evals/themes/checked.csv). They
were made by Claude, an AI assistant; no person has reviewed them yet.

| Held-out actions, 60 | Count |
|---|---|
| First theme right | 39 (65%, 95% interval 52% to 76%) |
| Second theme right | 9 |
| The summary doesn't say what was done | 1 |
| Wrong | 11 |

`grumble themes` scores itself against this file. If a codebook change gives an action different
themes from the ones it was judged with, the check counts it as stale, to be read again.

Most of the wrong ones fall into one of three patterns:
- **Collection read as debt relief.** Debt collectors' cases sometimes go to "debt relief and
  credit repair".
- **Fees read as something else.** Cases about fees charged to servicemembers, or about cancelling
  add-on products.
- **No theme fits.** A data breach, or a payment processor's work for other companies.

**Against the CFPB's tags.** The CFPB tags each action with products, and a few tags name a kind
of conduct. The assignment never sees the tags.

| Tag | Actions | Expected theme | First theme | First or second |
|---|---|---|---|---|
| Remittances | 9 | Payments, transfers and account errors | 9 | 9 |
| Debt Relief | 33 | Debt relief and credit repair | 29 | 30 |
| Fair Lending | 27 | Fair lending | 18 | 23 |
| Mortgage Servicing | 22 | Mortgage servicing and foreclosure | 11 | 16 |
| Debt Collection | 68 | Debt collection practices | 27 | 36 |
| Furnishing | 34 | Credit reporting accuracy | 10 | 18 |
| Student Loan Servicing | 15 | Student loans | 2 | 4 |

The tags where agreement is low are about the product, not the conduct. "Debt Collection" is on
lenders' cases too, and "Furnishing" is often one of several charges. Still, student loans is the
weakest theme: its cases usually land on the conduct (collection, servicing errors) rather than
the product.

## The themes over time

Actions by the year they were filed:

| Theme | 2012–14 | 2015–17 | 2018–20 | 2021–22 | 2023–25 | Total |
|---|---|---|---|---|---|---|
| Debt relief and credit repair | 16 | 23 | 15 | 8 | 5 | 67 |
| Payments, transfers and account errors | 5 | 5 | 11 | 11 | 17 | 49 |
| Fair lending | 6 | 15 | 5 | 5 | 8 | 39 |
| Kickbacks and referral fees | 17 | 18 | 0 | 0 | 1 | 36 |
| Debt collection practices | 3 | 18 | 6 | 4 | 5 | 36 |
| Advertising and marketing | 2 | 17 | 11 | 2 | 1 | 33 |
| Data reporting and record keeping | 4 | 8 | 11 | 2 | 7 | 32 |
| Mortgage servicing and foreclosure | 3 | 9 | 3 | 0 | 7 | 22 |
| Fees and charges | 6 | 5 | 4 | 2 | 4 | 21 |
| Credit reporting accuracy | 1 | 2 | 8 | 1 | 7 | 19 |
| Conduct not described | 0 | 11 | 2 | 1 | 3 | 17 |
| Student loans | 1 | 3 | 3 | 0 | 1 | 8 |
| Servicemember protections | 3 | 0 | 2 | 2 | 0 | 7 |
| **All actions** | **67** | **134** | **81** | **38** | **66** | **386** |

What stands out:
- **Payments and accounts became the main theme.** It went from 5 actions in each of the first
  two periods to 17 in 2023–25, a quarter of that period's actions. Those cases cover
  remittances, payment apps, prepaid cards and unauthorized debits.
- **Nearly all kickback and referral-fee cases were filed by 2017.** 35 of the 36 were filed up to 2017. 27 of the 36
  summaries mention referrals or kickbacks in so many words; the other 9 are short summaries
  that may be mis-themed.
- **Debt relief cases declined.** From 23 in 2015–17 to 5 in 2023–25.
- **Advertising cases came in waves.** 17 in 2015–17 and 11 in 2018–20 (many of those are the
  2020 sweep of mailers for VA-guaranteed mortgages), then 3 since.

These are counts of actions, not of harm: one action can cover millions of people or a few
hundred, and the number of actions per year changed a lot.

## Limits

- **One reader, an AI assistant.** The 60 verdicts are Claude's. They judge the summary, not the
  full orders, and a person may disagree on actions that involve several kinds of conduct.
- **The codebook was written by reading the actions.** The descriptions were revised once, on
  the first sample of 60. The held-out sample was drawn after that and not used to change them.
- **Summaries vary.** Seventeen summaries say only what was ordered, and some say less than the
  order does. The full orders are in the [order search](order-search.md); theming them would need
  the passages, not the summaries.
- **One theme each, plus a second.** Many actions involve more. The second theme catches some of
  this, not all.
