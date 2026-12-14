"""What is read from an enforcement order, as validated records (#62).

The action pages state the money ordered; the orders themselves state much more. A record keeps
a closed set of fields, each a choice from a fixed list or a number, so a model's answer can be
scored against a checked reference without judging free text. Every value carries the quote it
came from and the page it is on: a value whose quote is not in the order is left for review.
"""

from typing import Literal

from pydantic import BaseModel, Field

Law = Literal[
    "CFPA",  # Consumer Financial Protection Act of 2010, incl. unfair, deceptive or abusive acts
    "TILA",  # Truth in Lending Act, Regulation Z
    "RESPA",  # Real Estate Settlement Procedures Act, Regulation X
    "FCRA",  # Fair Credit Reporting Act, Regulation V
    "FDCPA",  # Fair Debt Collection Practices Act, Regulation F
    "ECOA",  # Equal Credit Opportunity Act, Regulation B
    "EFTA",  # Electronic Fund Transfer Act, Regulation E (incl. remittances)
    "TISA",  # Truth in Savings Act, Regulation DD
    "GLBA",  # Gramm-Leach-Bliley Act privacy rules, Regulation P
    "HMDA",  # Home Mortgage Disclosure Act, Regulation C
    "SAFE",  # SAFE Act (mortgage loan originator licensing), Regulations G and H
    "MAP",  # Mortgage Acts and Practices - Advertising, Regulation N
    "TSR",  # Telemarketing Sales Rule
    "MLA",  # Military Lending Act
    "CLA",  # Consumer Leasing Act, Regulation M
    "other",
]

Conduct = Literal[
    "deceptive_marketing",  # misleading advertising, sales claims or representations
    "unlawful_fees",  # fees or charges that were hidden, unauthorized or not allowed
    "unauthorized_accounts",  # accounts, products or enrollments without consent
    "debt_collection",  # unlawful collection: threats, debts not owed, harassment
    "credit_reporting",  # inaccurate furnishing, mishandled disputes or reports
    "discrimination",  # discrimination or redlining in credit
    "mortgage_servicing",  # servicing, loss mitigation, escrow or foreclosure failures
    "mortgage_origination",  # origination, kickbacks, loan officer pay or licensing
    "payments_and_transfers",  # remittances, transfers, payment processing errors
    "missing_disclosures",  # required disclosures or notices not given or wrong
    "data_reporting",  # inaccurate data reported to regulators (such as HMDA)
    "servicemembers",  # harm to servicemembers or veterans specifically
    "other",
]

Change = Literal[
    "stop_conduct",  # prohibited from repeating the conduct
    "compliance_program",  # compliance management, policies, training, board oversight
    "independent_review",  # an independent consultant or auditor
    "consumer_remediation",  # refunds, account or credit-report corrections for consumers
    "consumer_notices",  # notices to the consumers affected
    "reporting_to_cfpb",  # compliance plans or progress reports to the CFPB
    "industry_ban",  # banned from an industry, product or activity
    "other",
]


class Evidence(BaseModel):
    """Where a value came from: words copied exactly from the order, and the page they are on."""

    quote: str = Field(max_length=400, description="Words copied exactly from the order")
    page: int = Field(ge=1, description="The page of the order the quote is on, counted from 1")


class LawFound(Evidence):
    value: Law


class ConductFound(Evidence):
    value: Conduct


class ChangeFound(Evidence):
    value: Change


class AmountFound(Evidence):
    value: int = Field(ge=0, description="Whole US dollars, as ordered in this document")


class YearsFound(Evidence):
    value: int = Field(ge=1, le=99, description="How many years the order stays in force")


class OrderRecord(BaseModel):
    """Everything read from one order. Lists hold each kind once; amounts are null when the order
    states none of that kind."""

    laws: list[LawFound]
    conduct: list[ConductFound]
    changes: list[ChangeFound]
    civil_penalty_usd: AmountFound | None
    redress_usd: AmountFound | None
    disgorgement_usd: AmountFound | None
    term_years: YearsFound | None


LIST_FIELDS = ("laws", "conduct", "changes")
VALUE_FIELDS = ("civil_penalty_usd", "redress_usd", "disgorgement_usd", "term_years")
