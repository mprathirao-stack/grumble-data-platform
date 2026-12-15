# About the data

Grumble uses one public dataset: the CFPB's
[Consumer Complaint Database](https://www.consumerfinance.gov/data-research/consumer-complaints/).
This page explains what the database contains, how a complaint gets into it, what it leaves out,
and how to read it fairly. It quotes the CFPB's own pages, read on 11 December 2026, and adds
numbers from Grumble's copy of the data.

## In short

- **What it is:** complaints about consumer financial products (credit reports, debt collection,
  credit cards, mortgages, bank accounts and more) that the CFPB sent to companies for a response.
- **Who publishes it:** the Consumer Financial Protection Bureau, a US federal agency. Grumble is
  not affiliated with it.
- **How big it is:** 19.7 million complaints about 8,259 companies, received from 1 December 2011
  to 9 December 2026 (Grumble's copy of 9 December 2026).
- **How often it changes:** "The database generally updates daily."
- **What it is not:** "This database is not a statistical sample of consumers' experiences in the
  marketplace." A complaint is one person's account, not a finding that a company did anything
  wrong.
- **Who may use it:** the CFPB says "All complaint data we publish is freely available for anyone to
  use, analyze, and build on." As a work of the US government, it is generally in the public domain
  in the United States.

## How a complaint gets into the database

1. **A consumer submits a complaint** to the CFPB, almost always on its website. Of the 19.7
   million complaints, 96.7% came in through the web; the rest came by referral from another
   agency, phone, post, fax or email.
2. **The CFPB sends it to the company** through a secure portal. If another government agency is
   better placed to help, the CFPB sends the complaint there instead, and it is never published.
3. **The company responds.** "Companies generally respond in 15 days. In some cases, the company
   will let you know their response is in progress and provide a final response in 60 days."
4. **The CFPB publishes it** "after the company responds, confirming a commercial relationship with
   the consumer, or after 15 days, whichever comes first." Personal details (names, contact
   details, account numbers, Social Security numbers, attached documents) are never published.
5. **It can still change.** A response marked "In progress" is later replaced by a final one, and
   the company may add a public response up to 180 days after the complaint was sent. The database
   has no "last updated" field, so Grumble finds these changes by comparing copies of the file
   (see the [Changes section](https://grumble.mprathi.com/#changes) of the site).

## What each complaint records

The download has 15 columns. The definitions are the CFPB's, from its
[field reference](https://cfpb.github.io/api/ccdb/fields.html); the last column is the name used
in Grumble's warehouse.

| CFPB field | What it means | In Grumble |
|---|---|---|
| Complaint ID | "The unique identification number for a complaint" | `complaint_id` |
| Date received | "The date the CFPB received the complaint" | `date_received` |
| Date sent to company | "The date the CFPB sent the complaint to the company" | `date_sent_to_company` |
| Product | "The type of product the consumer identified in the complaint" | `product`, grouped into a stable `product_family` |
| Sub-product | The sub-type of product, where the product has one | `sub_product` |
| Issue | "The issue the consumer identified in the complaint" (the choices depend on the product) | `issue` |
| Sub-issue | The sub-type of issue, where the issue has one | `sub_issue` |
| Company | "The complaint is about this company" | `company_name` |
| State | The state of the consumer's mailing address | `state` |
| ZIP code | The consumer's ZIP code, shortened for privacy (below) | `zip5`, `zip3` |
| Tags | "Older American" (62 or older) or "Servicemember" (including veterans and their families) | `is_older_american`, `is_servicemember` |
| Submitted via | "How the complaint was submitted to the CFPB" | `submitted_via` |
| Company response to consumer | How the company closed the complaint, for example "Closed with explanation" | `company_response` |
| Timely response? | "Whether the company gave a timely response" (yes or no) | `is_timely` |
| Company public response | The company's optional public statement, chosen from a set list | `company_public_response` |

ZIP codes: the full five digits are published unless the area has fewer than 20,000 people. Then
only the first three digits are published, and if that area is also under 20,000 people, none.

## What Grumble's copy looks like

Numbers from Grumble's copy of 9 December 2026, all 19,739,532 complaints:

- **Credit reporting dominates.** 82.7% of complaints are about credit reporting, and 79.3% are
  about the three nationwide credit bureaus. Debt collection is next at 6.4%, then credit cards
  (2.9%) and bank accounts (2.6%).
- **Most complaints are recent.** 2026 alone has 7.06 million complaints, more than a third of
  the total, against 0.8 million in 2022. Credit reporting accounts for 93% of that growth.
- **Nearly every response is on time.** 99.4% of complaints are marked as a timely response.
- **Most are closed with an explanation.** 62% are "Closed with explanation", 33% "Closed with
  non-monetary relief", 3.2% are still "In progress", and 1.2% "Closed with monetary relief".

## What the database leaves out

- **Complaints sent to other regulators.** "We do not publish complaints that the Bureau refers to
  other regulators, such as complaints about depository institutions with less than $10 billion in
  assets." Complaints about banks and credit unions below that size are therefore missing.
- **The consumer's own words.** Narratives were published from 2015, with the consumer's consent.
  In September 2026 the CFPB announced: "Consumers' complaint narratives and complaint data
  visualizations have been removed from the database." Grumble drops the narrative columns from
  older copies on load and never stores or publishes them.
- **Whether the consumer disputed the response.** The CFPB stopped offering a dispute on 24 April
  2017 and removed the "Consumer disputed" and "Consumer consent provided" columns from the
  download in June 2026.
- **Anything that identifies a person.** See step 4 above.

## How it has changed

Products joined the database at different times, so a product's early years are not comparable
with later ones.

| When | Change |
|---|---|
| June 2012 | First release: credit card complaints, later back-filled to 1 December 2011 |
| March 2013 | Mortgages (from 1 December 2011); bank accounts, private student loans and other consumer loans (from 1 March 2012) |
| May 2013 | Credit reporting (from 22 October 2012) and money transfers (from 4 April 2013) |
| November 2013 | Debt collection (from 10 July 2013) |
| July 2014 | Payday loans (from 6 November 2013) |
| January 2015 | Prepaid cards and other financial services (from 19 July 2014) |
| June 2015 | Consumer narratives and company public responses (from 19 March 2015) |
| September 2016 | Federal student loan servicing (from 25 February 2016) and virtual currency (from 11 August 2014) |
| April 2017 | New complaint form with reorganised products and issues; the dispute option ends |
| August 2023 | Products and issues reorganised again |
| September 2025 | The "Consumer consent" filter is removed |
| June 2026 | "Consumer disputed" and "Consumer consent provided" removed from the download |
| July 2026 | Filtered exports limited to 100,000 complaints; the full download remains |
| September 2026 | Narratives and the CFPB's own charts removed |
| 2026 | Products and issues updated again |

When products and issues are reorganised, old complaints keep the names the consumer picked at the
time: "historical complaint data preserves the specific products and issues the consumer selected."
That is why the same product can appear under several names. Grumble maps the 21 product names to
stable families in a reviewed table
([product_families.csv](../transform/seeds/product_families.csv)), with the years each name was in
use.

Sources: the CFPB's [database page](https://www.consumerfinance.gov/data-research/consumer-complaints/),
[how complaint data is shared](https://www.consumerfinance.gov/complaint/data-use/),
[the complaint process](https://www.consumerfinance.gov/complaint/process/), and the API
documentation's [overview](https://cfpb.github.io/api/ccdb/),
[field reference](https://cfpb.github.io/api/ccdb/fields.html) and
[release notes](https://cfpb.github.io/api/ccdb/release-notes.html).

## How to read it fairly

| Limit | Why it matters | What Grumble does |
|---|---|---|
| Not a sample | Counts show who complains, not how often things go wrong | Never ranks "worst companies"; findings say what the data cannot show |
| Big companies get more complaints | The CFPB asks readers to "consider company size and market share" | Compares a company with its own history, and the largest banks per $1 billion of deposits ([fair comparisons](fair-comparisons.md)) |
| Big states get more complaints | The CFPB asks readers to consider "the size of the population" | Compares states per 100,000 people ([fair comparisons](fair-comparisons.md)) |
| Recent days are incomplete | Complaints are published up to 15 days after they arrive; comparing snapshots, a day's count is final about 21 days after filing | The site shades the last 21 days instead of hiding them, and the forecast estimates where they will end up |
| Records change after publication | Responses, products and company names are updated | Keeps every copy in the lake and a full history of each complaint |
| Product names changed | The same product appears under several names | Maps every name to a stable product family |
| Products started at different times | Early years undercount newer products | This page lists when each product joined |
| Smaller banks are missing | Their complaints go to other regulators | This page says so; bank comparisons cover only banks with $10 billion or more of deposits ([fair comparisons](fair-comparisons.md)) |
| One market dominates | 83% of complaints are about credit reporting | Shows product families separately, and gives the credit bureaus a chart of their own |

Complaints are "not 'information' for purposes of the Information Quality Act", in the CFPB's
words: they are what consumers reported, not facts the CFPB has checked.
