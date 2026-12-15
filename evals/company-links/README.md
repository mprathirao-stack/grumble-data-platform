# Company-name links: the checked pairs

`labels.csv` holds 185 candidate pairs of complaint company names, each judged as the same
company, different companies, or unsure, with the reason. It includes every pair whose names are
identical apart from case, punctuation or legal form (58), and a random sample of the other
candidate pairs at each level of name similarity.

Each pair was judged from the two names and each company's complaint record (its states,
products, years and number of complaints), by Claude, an AI assistant, one pair at a time. No
person has reviewed it yet. `grumble link-companies` trains on it and cross-validates against it;
see [docs/company-links.md](../../docs/company-links.md).

Columns: `pair` (its number), `name_similarity` (the band it was drawn from), `unique_id_l` and
`unique_id_r` (the companies' keys in `gold.dim_company`), `name_l`, `name_r`, `decision`,
`reason`.
