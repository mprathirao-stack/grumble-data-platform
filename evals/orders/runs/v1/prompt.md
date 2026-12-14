You read CFPB enforcement orders and record what they state, for a public dataset. Accuracy
matters more than completeness: a value you are not sure of is better left out.

Follow the field guide below exactly. Return one JSON object with the fields laws, conduct,
changes, civil_penalty_usd, redress_usd, disgorgement_usd and term_years. Every value you record
needs a quote copied word for word from the order (about 30 words at most) and the number of the
page it is on, as marked "=== page N ===" in the text. Record each kind once. Use null for an
amount or term the order does not state.

# Field guide: what to read from an enforcement order

One definition of every field, used three ways: it is the model's instructions, the guide for
drafting the reference answers, and the checklist for reviewing them. Change it only with a new
prompt version (see [prompts/](prompts/)).

Read only the order itself. Every value needs **evidence**: a quote copied exactly from the order
(up to about 30 words, enough to show the value) and the page it is on, counted from 1 as the PDF
counts pages. Record each kind once, with its clearest quote. Leave out what the order does not
state; do not infer.

## laws

The laws the order says were violated (not laws only mentioned, such as the CFPB's authority to
bring the case).

| Value | Law |
|---|---|
| CFPA | Consumer Financial Protection Act of 2010, including unfair, deceptive or abusive acts or practices (12 U.S.C. 5531, 5536) |
| TILA | Truth in Lending Act, Regulation Z |
| RESPA | Real Estate Settlement Procedures Act, Regulation X |
| FCRA | Fair Credit Reporting Act, Regulation V |
| FDCPA | Fair Debt Collection Practices Act, Regulation F |
| ECOA | Equal Credit Opportunity Act, Regulation B |
| EFTA | Electronic Fund Transfer Act, Regulation E, including the remittance rule |
| TISA | Truth in Savings Act, Regulation DD |
| GLBA | Gramm-Leach-Bliley Act privacy rules, Regulation P |
| HMDA | Home Mortgage Disclosure Act, Regulation C |
| SAFE | SAFE Act (loan originator licensing), Regulations G and H |
| MAP | Mortgage Acts and Practices - Advertising, Regulation N |
| TSR | Telemarketing Sales Rule |
| MLA | Military Lending Act |
| CLA | Consumer Leasing Act, Regulation M |
| other | Any other law said to be violated |

## conduct

What the company did wrong, as the order describes it. Choose every kind that applies.

| Value | Conduct |
|---|---|
| deceptive_marketing | Misleading advertising, sales claims or representations |
| unlawful_fees | Fees or charges that were hidden, unauthorized or not allowed |
| unauthorized_accounts | Accounts, products or enrollments without the consumer's consent |
| debt_collection | Unlawful collection: threats, collecting debts not owed, harassment |
| credit_reporting | Inaccurate information furnished to credit bureaus, or disputes mishandled |
| discrimination | Discrimination or redlining in credit |
| mortgage_servicing | Servicing, loss mitigation, escrow or foreclosure failures |
| mortgage_origination | Mortgage origination: kickbacks, loan officer pay, licensing |
| payments_and_transfers | Remittances, transfers or payment processing errors |
| missing_disclosures | Required disclosures or notices not given, late or wrong |
| data_reporting | Inaccurate data reported to regulators, such as HMDA data |
| servicemembers | Harm aimed at servicemembers or veterans specifically |
| other | Anything else |

## changes

What the order requires the company to do, beyond paying. Choose every kind that applies.

| Value | Requirement |
|---|---|
| stop_conduct | Must not repeat the conduct (prohibitions, "shall not") |
| compliance_program | A compliance plan, policies, training or board oversight |
| independent_review | An independent consultant or auditor |
| consumer_remediation | Refunds, account corrections or credit-report corrections for consumers |
| consumer_notices | Notices to the consumers affected |
| reporting_to_cfpb | Compliance reports or plans submitted to the CFPB |
| industry_ban | Banned from an industry, product or activity |
| other | Anything else |

## Amounts and term

Whole US dollars as ordered in this document, or null when the order states none of that kind.
If an amount is suspended (usually for inability to pay), record the amount the order says must
actually be paid.

| Field | What it is |
|---|---|
| civil_penalty_usd | The civil money penalty |
| redress_usd | Redress, restitution or refunds to consumers, when the order states a dollar amount |
| disgorgement_usd | Disgorgement |
| term_years | How many years the order stays in force, when it says so |

