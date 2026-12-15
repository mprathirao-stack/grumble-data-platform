# Linking company names

The CFPB lists each complaint under the company name registered on its portal. Some companies
appear under more than one name: "Flagstar Bank, N.A." and "Flagstar Bank, National Association",
or "SETERUS INC" with 1 complaint beside "Seterus, Inc." with 4,486. Other names look alike but
belong to different firms: "Merchants Credit Corporation" gets most of its complaints from
Washington, "Merchants Credit LLC" from Illinois.

[`src/grumble/company_links.py`](../src/grumble/company_links.py) scores every likely pair of the
8,265 names with a match probability, using Splink (MIT). Pairs at 50% or more are linked, and
linked names form groups. Run it with `uv run grumble link-companies`. It writes the links, the
groups, the model and a summary to the data folder's `links/`. It is not part of the daily run, and
the site doesn't use the groups.

## How it decides

Two names are compared only if they share a first word or their first five letters (66,248 pairs
instead of 34 million). Each pair is compared on:

| Comparison | Levels |
|---|---|
| Name | The same apart from case and punctuation; the same apart from the legal form too ("Inc.", "LLC"); Jaro-Winkler similarity over 0.95; over 0.88; less |
| The CFPB's qualifier in brackets, such as "(OR)" | Neither name has one; both have the same one; otherwise |
| Where the complaints come from | Cosine similarity of the two companies' shares of complaints by state: over 0.9, 0.6, 0.3, less |
| What the complaints are about | The same for product families: over 0.9, 0.5, less |

This is the Fellegi-Sunter model that Splink implements. Each level gets a weight from two chances:
how often it happens between two names of the same company (m), and between two random names (u).
The weights add up, with a prior, to a match probability.

- **u** comes from a million random pairs. Identical names are too rare to sample, so their u is
  counted over all pairs (58 pairs have the same name apart from legal form, out of 34 million).
- **m** comes from the hand-checked pairs that are the same company, with half an extra count per
  level so that no level is impossible.
- **One weight is set by hand:** a qualifier on one name but not the other, or two different
  ones, counts as strong evidence of two companies. The CFPB adds a qualifier when a new company's
  name is already taken. All 12 such pairs decided in the checked sample were two companies, but
  the m and u counts can't show it: the u side counts random pairs, where qualifiers are rare anyway.
- **The prior** is the share of identical names that were the same company in the sample (18 of 33
  decided), times the number of identical-name pairs, over all pairs.

**What didn't work first.** Splink usually learns m without labels, by expectation maximisation.
Here it learned nothing useful: about 30 pairs in 34 million are the same company, too few for it
to find. It settled on "names that share a word", which is not the same thing.

## The checked sample

[`evals/company-links/labels.csv`](../evals/company-links/labels.csv) holds 185 candidate pairs,
each with a decision (same, different or unsure) and the reason. It includes every pair of
identical names (58) and a random sample of the others at each level of name similarity. Each pair
was judged from the two names and each company's complaint record: its states, products, years
and number of complaints. Claude, an AI assistant, did the checking, one pair at a time; no person
has reviewed it yet.

| Name similarity | Pairs checked | Same | Different | Unsure |
|---|---|---|---|---|
| Identical apart from legal form | 58 (all) | 18 | 15 | 25 |
| Jaro-Winkler 0.97 and over | 27 | 0 | 22 | 5 |
| 0.93 to 0.97 | 50 | 0 | 46 | 4 |
| 0.90 to 0.93 | 30 | 0 | 30 | 0 |
| Under 0.90 | 20 | 0 | 20 | 0 |

Every same-company pair had identical names apart from case, punctuation or legal form. Not one
of the 127 merely similar pairs was the same company (95% interval 0% to 3%). Even identical names
were often different firms: 15 of the 33 decided ones. Small collectors and lenders share generic
names ("Credit Service, Inc.", "First Mortgage Corporation"), and their complaints come from their
own region. "Unsure" mostly means too few complaints to tell (a name with one or two).

## Results

Cross-validated: the labels were split in two by pair number, the model trained on one half and
scored on the other, then the other way round. Unsure pairs are left out.

| | |
|---|---|
| Links that were the same company (precision) | 14 of 14 (95% interval 78% to 100%) |
| Same-company pairs that were linked (recall) | 14 of 18 (95% interval 55% to 91%) |

The four missed pairs are ones where one name has only a complaint or two, so its states and
products say little. Examples are "Phelan Hallinan Diamond & Jones, PLLC" (1 complaint, from
Florida) and the firm's other entries (Pennsylvania and New Jersey).

Trained on all the labels and run on every name, the model links 19 pairs (38 names). All of them
have identical names apart from case, punctuation or legal form. That is most of the result: **the
CFPB's company list has few true duplicates.** A pair that is merely similar was never linked.

The reviewed enforcement matches give one more check. They name five parties that match more than
one complaint name, which makes seven pairs. Three are linked (Flagstar, OneMain Finance in upper
and lower case, Seterus). The four others are not:
- A parent and a subsidiary with different names, three of them: U.S. Bancorp and a U.S. Bank
  branch, and OneMain Financial Holdings with each OneMain Finance name. Name linking can't find
  those; ownership data can (the [fair comparisons](fair-comparisons.md) group banks by their
  holding company).
- Flagship Financial Group, whose two names have different products and years (mortgages until
  2021, credit reporting from 2026). The sample marks it unsure.

## Limits

- **The sample was checked by an AI assistant, not a person.** A person reading
  `labels.csv` would make the scores firmer, especially for the 34 unsure pairs.
- **Small numbers.** 18 same-company pairs train the m weights, and the precision and recall rest on
  14 and 18 pairs, hence the wide intervals.
- **Names only, plus where and what.** Renamed companies (Nationstar and Mr. Cooper) and corporate
  families are out of reach.
- **A link is a proposal.** Nothing in the site or the warehouse merges companies on it.
