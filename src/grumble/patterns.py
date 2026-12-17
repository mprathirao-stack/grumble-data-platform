"""What people complain about (#158): the most common kinds of complaint, each with an example.

A pattern is one product family with one CFPB issue and sub-issue, the labels a consumer picks when
complaining. The page shows 20 patterns outside credit reporting (the most common one from each
product area first, then the next most common overall) and the 5 most common in credit reporting,
over the last 12 full months. A month is full once it ended 21 days before the newest complaint,
because recent complaints are still being published. Labels are never joined: when the CFPB
renames one, the new label is a new pattern.

Consumers' own words are not in the data (the CFPB withdrew them), so the examples come from
elsewhere:

- a made-up example, written by a local open model from the labels alone. It waits on the approval
  desk until a person accepts it (`grumble examples`), and is marked as made up on the page;
- a real case, where one fits: a CFPB enforcement action, paired by hand in `CASES` below.

A made-up example that names a company is never kept: the model is not given any, `faults` rejects
a draft with one, and publishing checks the approved text again.
"""

import hashlib
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb
import httpx

from grumble import companies, desk

FILE = "patterns.json"
CREDIT = "Credit reporting"
OTHER_PATTERNS, CREDIT_PATTERNS, MONTHS, SETTLE_DAYS = 20, 5, 12, 21
KIND = "example"
ATTEMPTS = 4
MAX_WORDS = 70

type Label = tuple[str, str, str | None]

# plain-English names, by product family, issue and sub-issue; a label without one shows as it is
NAMES: dict[Label, str] = {
    (
        "Debt collection",
        "Attempts to collect debt not owed",
        "Debt is not yours",
    ): "A debt they say isn't theirs",
    (
        "Debt collection",
        "Took or threatened to take negative or legal action",
        "Threatened or suggested your credit would be damaged",
    ): "Told that a debt could affect their credit",
    (
        "Debt collection",
        "Attempts to collect debt not owed",
        "Debt was result of identity theft",
    ): "A debt they say came from identity theft",
    (
        "Debt collection",
        "Written notification about debt",
        "Didn't receive enough information to verify debt",
    ): "Not enough information, they say, to verify a debt",
    (
        "Debt collection",
        "False statements or representation",
        "Attempted to collect wrong amount",
    ): "A debt amount they disagree with",
    (
        "Debt collection",
        "Attempts to collect debt not owed",
        "Debt was paid",
    ): "A debt they say they already paid",
    (
        "Debt collection",
        "Written notification about debt",
        "Didn't receive notice of right to dispute",
    ): "Not told, they say, of the right to dispute a debt",
    (
        "Debt collection",
        "Written notification about debt",
        "Notification didn't disclose it was an attempt to collect a debt",
    ): "A notice they say didn't mention collecting a debt",
    (
        "Credit cards",
        "Problem with a purchase shown on your statement",
        "Credit card company isn't resolving a dispute about a purchase on your statement",
    ): "A card purchase dispute they say isn't resolved",
    (
        "Credit cards",
        "Problem with a purchase shown on your statement",
        "Card was charged for something you did not purchase with the card",
    ): "A card charge they say they didn't make",
    (
        "Credit cards",
        "Getting a credit card",
        "Card opened without my consent or knowledge",
    ): "A credit card they say they didn't open",
    (
        "Credit cards",
        "Fees or interest",
        "Problem with fees",
    ): "Credit card fees they disagree with",
    (
        "Bank accounts",
        "Managing an account",
        "Deposits and withdrawals",
    ): "Trouble they report putting money in or taking it out",
    (
        "Bank accounts",
        "Managing an account",
        "Problem using a debit or ATM card",
    ): "Trouble they report using a debit or ATM card",
    (
        "Bank accounts",
        "Problem with a lender or other company charging your account",
        "Transaction was not authorized",
    ): "An account charge they say they didn't authorize",
    (
        "Bank accounts",
        "Closing an account",
        "Company closed your account",
    ): "A bank account closed by the bank",
    (
        "Money transfers and virtual currency",
        "Fraud or scam",
        None,
    ): "A transfer they say was a scam",
    (
        "Money transfers and virtual currency",
        "Unauthorized transactions or other transaction problem",
        None,
    ): "A transfer they say they didn't authorize, or another transfer problem",
    (
        "Mortgage",
        "Trouble during payment process",
        "Escrow, taxes, or insurance",
    ): "How mortgage escrow, taxes or insurance were handled",
    (
        "Student loans",
        "Dealing with your lender or servicer",
        "Received bad information about your loan",
    ): "Student loan information they say was wrong",
    (
        "Payday, title and personal loans",
        "Charged fees or interest you didn't expect",
        None,
    ): "Loan fees or interest they didn't expect",
    (
        "Vehicle and consumer loans",
        "Managing the loan or lease",
        "Billing problem",
    ): "A billing problem they report on a car loan or lease",
    (
        "Prepaid cards",
        "Problem with a purchase or transfer",
        "Card company isn't resolving a dispute about a purchase or transfer",
    ): "A prepaid card dispute they say isn't resolved",
    (
        "Debt or credit management",
        "Confusing or missing disclosures",
        None,
    ): "Debt relief or credit repair terms they found unclear",
    (
        CREDIT,
        "Incorrect information on your report",
        "Information belongs to someone else",
    ): "Report information they say belongs to someone else",
    (
        CREDIT,
        "Improper use of your report",
        "Reporting company used your report improperly",
    ): "A use of their report they say was improper",
    (
        CREDIT,
        "Incorrect information on your report",
        "Account information incorrect",
    ): "Account details on their report they say are wrong",
    (
        CREDIT,
        "Problem with a company's investigation into an existing problem",
        "Investigation took more than 30 days",
    ): "A dispute they say took more than 30 days",
    (
        CREDIT,
        "Problem with a company's investigation into an existing problem",
        "Their investigation did not fix an error on your report",
    ): "A dispute they say didn't fix an error",
    (
        CREDIT,
        "Improper use of your report",
        "Credit inquiries on your report that you don't recognize",
    ): "Credit checks they don't recognize",
}

# CFPB actions about the same problem, read and paired by hand: the action's id and what the CFPB
# found or alleged, from its own summary. Date, link and status come from the data. A pattern with
# no close match has none. The text names no company or product.
CASES: dict[Label, tuple[str, str]] = {
    ("Debt collection", "Attempts to collect debt not owed", "Debt is not yours"): (
        "portfolio-recovery-associates",
        "The CFPB found that the company bought debts that were potentially inaccurate or lacking"
        " documentation, and collected payments on them without first substantiating the debt.",
    ),
    (
        "Debt collection",
        "Attempts to collect debt not owed",
        "Debt was result of identity theft",
    ): (
        "fco-and-sobota",
        "The CFPB alleged that the debt collector kept sending credit bureaus information that"
        " people said came from identity theft, before finding out whether it was accurate.",
    ),
    (
        "Debt collection",
        "Written notification about debt",
        "Didn't receive enough information to verify debt",
    ): (
        "phoenix-financial-services-llc",
        "The CFPB found that the debt collector sent more collection letters to people who had"
        " disputed a debt in writing, before giving them a verification of it.",
    ),
    (
        "Credit cards",
        "Problem with a purchase shown on your statement",
        "Credit card company isn't resolving a dispute about a purchase on your statement",
    ): (
        "goldman-sachs-bank-usa",
        "The CFPB found that the bank failed to reasonably investigate some credit card disputes"
        " and to send the required letters about them on time.",
    ),
    ("Credit cards", "Getting a credit card", "Card opened without my consent or knowledge"): (
        "us-bank-national-association",
        "The CFPB found that the bank issued credit cards and opened accounts for certain people"
        " without their knowledge and consent.",
    ),
    (
        "Bank accounts",
        "Problem with a lender or other company charging your account",
        "Transaction was not authorized",
    ): (
        "enova-international-inc-2023",
        "The CFPB found that the online lender debited, or tried to debit, people's bank accounts"
        " without their authorization.",
    ),
    ("Money transfers and virtual currency", "Fraud or scam", None): (
        "block-inc",
        "The CFPB found that a payment app's owner didn't take timely and effective measures to"
        " prevent, detect and address fraud on the app.",
    ),
    (
        "Student loans",
        "Dealing with your lender or servicer",
        "Received bad information about your loan",
    ): (
        "citibank-na-student-loan-servicing",
        "The CFPB said that the bank misled borrowers about a tax deduction on their student loan"
        " interest and about how much they had to pay each month.",
    ),
    (
        "Payday, title and personal loans",
        "Charged fees or interest you didn't expect",
        None,
    ): (
        "onemain-financial-holdings-llc-et-al",
        "The CFPB found that the lender misled people into believing they had to buy add-on"
        " products to get a loan, and didn't refund all the interest when they canceled.",
    ),
    ("Vehicle and consumer loans", "Managing the loan or lease", "Billing problem"): (
        "usasf-servicing-llc",
        "The CFPB alleged that the auto loan servicer billed 34,000 people twice in each billing"
        " cycle for insurance that protects the lender.",
    ),
    (
        "Prepaid cards",
        "Problem with a purchase or transfer",
        "Card company isn't resolving a dispute about a purchase or transfer",
    ): (
        "bank-of-america-na-2",
        "The CFPB found that the bank denied prepaid card holders' reports of errors, and froze"
        " their accounts, based solely on a flawed fraud filter.",
    ),
    (CREDIT, "Improper use of your report", "Reporting company used your report improperly"): (
        "state-farm-bank-fsb",
        "The CFPB found that the bank obtained people's credit reports without a purpose the law"
        " allows.",
    ),
    (CREDIT, "Incorrect information on your report", "Account information incorrect"): (
        "american-honda-finance-corporation-2025",
        "The CFPB found that the lender let people put off car payments during the pandemic and"
        " then reported them as late.",
    ),
    (
        CREDIT,
        "Problem with a company's investigation into an existing problem",
        "Their investigation did not fix an error on your report",
    ): (
        "equifax-inc-and-equifax-information-services-llc",
        "The CFPB found that the credit bureau failed to properly investigate disputed information"
        " and let deleted errors return to people's files.",
    ),
}


def key(label: Label) -> str:
    """A short id for a pattern that stays the same while its labels do."""
    family, issue, sub = label
    digest = hashlib.sha256(json.dumps([family, issue, sub]).encode()).hexdigest()[:8]
    return f"{companies.slugify(sub or issue)[:40].strip('-')}-{digest}"


def name(label: Label) -> str:
    return NAMES.get(label, label[2] or label[1])


def window(con: duckdb.DuckDBPyConnection) -> list[str]:
    """The first day of each of the last 12 full months, oldest first."""
    [(newest,)] = con.sql("select max(date_received) from gold.fct_complaints").fetchall()
    # the month before the one that contains this day ended at least 21 days before the newest
    month = (newest - timedelta(days=SETTLE_DAYS - 1)).replace(day=1)
    months = []
    for _ in range(MONTHS):
        month = (month - timedelta(days=1)).replace(day=1)
        months.append(month.isoformat())
    return months[::-1]


def chosen(con: duckdb.DuckDBPyConnection, months: list[str]) -> list[dict[str, Any]]:
    """The patterns on the page with their counts, credit reporting last, each list most common
    first."""
    cursor = con.execute(
        """
        with monthly as (
            select p.product_family as family, f.issue, f.sub_issue,
                   date_trunc('month', f.date_received)::date::varchar as month,
                   count(*) as complaints,
                   count(*) filter (where not f.is_in_progress) as closed,
                   count(*) filter (where not f.is_in_progress and f.is_closed_with_relief)
                       as relief
            from gold.fct_complaints f join gold.dim_product p using (product_key)
            where f.date_received >= $first::date
              and f.date_received < $last::date + interval 1 month
            group by all
        ), patterns as (
            select family, issue, sub_issue, sum(complaints)::bigint as complaints,
                   sum(closed)::bigint as closed, sum(relief)::bigint as relief,
                   map_from_entries(list((month, complaints))) as by_month
            from monthly group by all
        ), ranked as (
            select *, row_number() over (
                partition by family order by complaints desc, issue, sub_issue) as in_family
            from patterns
        ), listed as (
            select *, family = $credit as is_credit, row_number() over (
                partition by family = $credit
                order by (in_family = 1) desc, complaints desc, issue, sub_issue) as place
            from ranked
        )
        select family, issue, sub_issue, complaints, closed, relief, by_month, is_credit
        from listed
        where place <= case when is_credit then $credit_patterns else $other_patterns end
        order by is_credit, complaints desc, issue, sub_issue
        """,
        {
            "first": months[0],
            "last": months[-1],
            "credit": CREDIT,
            "credit_patterns": CREDIT_PATTERNS,
            "other_patterns": OTHER_PATTERNS,
        },
    )
    columns = [d[0] for d in cursor.description]
    return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


def case(con: duckdb.DuckDBPyConnection, label: Label) -> dict[str, Any] | None:
    """The real case paired with a pattern, if the enforcement data still has it. It is there to
    show a subject, not a company, so it carries no name; the link leads to the CFPB's page."""
    if label not in CASES:
        return None
    action, text = CASES[label]
    found = con.execute(
        "select filed_on::varchar, url, is_closed"
        " from gold.fct_enforcement_actions where action_id = ?",
        [action],
    ).fetchall()
    if not found:
        return None
    [(filed_on, url, closed)] = found
    return {"filed_on": filed_on, "url": url, "closed": closed, "text": text}


def company_names(con: duckdb.DuckDBPyConnection) -> list[str]:
    return [n for (n,) in con.sql("select company_name from gold.dim_company").fetchall()]


# names people know that are not how a company appears in the complaint data
BRANDS = [
    "Amazon", "Apple", "Cash App", "Chase", "Citi", "FICO", "Google", "Mastercard", "PayPal",
    "Venmo", "Visa", "Walmart", "Zelle",
]  # fmt: skip
PEOPLE = ["Ada", "Rex", "Mina", "Omar", "Lena", "Theo", "Clara", "Ivan", "Nora", "Hugo"]
SUFFIX = re.compile(
    r"[\s,]+(inc|llc|l\.l\.c|corp|corporation|company|co|ltd|lp|llp|pc|plc|na|n\.a|fsb|holdings?"
    r"|group|national association)\.?$",
    re.IGNORECASE,
)
SPREAD = re.compile(
    r"%|\bpercent\b|\b(many|most|thousands|millions|countless) (of )?(people|consumers|customers"
    r"|borrowers|complaints)\b|\b(often|usually|commonly|typically)\b",
    re.IGNORECASE,
)


def named(text: str, names: list[str]) -> str | None:
    """The first company named in the text. Every word of the name must be there with a capital:
    "Discover" is a company, "discover" is not."""
    words = re.findall(r"[\w&']+", text)
    said = {
        " ".join(words[i : i + n]).lower()
        for n in range(1, 7)
        for i in range(len(words) - n + 1)
        if all(w[0].isupper() or w[0].isdigit() or w == "&" for w in words[i : i + n])
    }
    people = {p.lower() for p in PEOPLE}
    # capitalized only because a sentence starts with them, or not a name at all
    plain = {"a", "an", "the", "when", "after", "they", "now", "one", "credit", "bank", "i"}
    for full in [*BRANDS, *names]:
        short = full
        while (cut := SUFFIX.sub("", short)) != short:
            short = cut
        plain_name = " ".join(re.findall(r"[\w&']+", short)).lower()
        if plain_name and plain_name in said - people - plain:
            return full
    return None


def faults(text: str, names: list[str]) -> list[str]:
    """Why an example can't be used; empty when it can."""
    found = []
    if not text.strip():
        return ["it is empty"]
    if company := named(text, names):
        found.append(f"it names a company ({company})")
    if SPREAD.search(text):
        found.append("it says how common something is")
    if len(text.split()) > MAX_WORDS:
        found.append(f"it is longer than {MAX_WORDS} words")
    return found


def example(data_dir: Path, pattern: str, names: list[str]) -> dict[str, Any] | None:
    """The made-up example a person approved, or None. One that names a company is left out even
    then: an edit on the desk could have added it."""
    draft = desk.approved(data_dir, f"{KIND}-{pattern}")
    if draft is None or named(draft["text"], names):
        return None
    return {
        "text": draft["text"],
        "model": draft["model"],
        "changed": draft["state"] == desk.CHANGED,
    }


def build(con: duckdb.DuckDBPyConnection, data_dir: Path) -> dict[str, Any]:
    months = window(con)
    names = company_names(con)
    totals = dict(
        con.execute(
            """
            select p.product_family = ? as is_credit, count(*)
            from gold.fct_complaints f join gold.dim_product p using (product_key)
            where f.date_received >= ?::date and f.date_received < ?::date + interval 1 month
            group by all
            """,
            [CREDIT, months[0], months[-1]],
        ).fetchall()
    )
    lists: dict[bool, list[dict[str, Any]]] = {False: [], True: []}
    for row in chosen(con, months):
        label = (row["family"], row["issue"], row["sub_issue"])
        counts = [row["by_month"].get(m, 0) for m in months]
        lists[row["is_credit"]].append(
            {
                "key": key(label),
                "name": name(label),
                "family": row["family"],
                "issue": row["issue"],
                "sub_issue": row["sub_issue"],
                "complaints": row["complaints"],
                # of the complaints a company has closed; null when none are
                "relief_share": round(row["relief"] / row["closed"], 4) if row["closed"] else None,
                "by_month": counts,
                "example": example(data_dir, key(label), names),
                "case": case(con, label),
            }
        )
    return {
        "months": months,
        "other": {"complaints": totals.get(False, 0), "patterns": lists[False]},
        "credit_reporting": {"complaints": totals.get(True, 0), "patterns": lists[True]},
    }


def publish(con: duckdb.DuckDBPyConnection, data_dir: Path, out_dir: Path) -> Path:
    target = out_dir / FILE
    target.write_text(json.dumps(build(con, data_dir), indent=1, ensure_ascii=False) + "\n")
    return target


PROMPT = f"""You write one short made-up example of a problem, to help a reader understand a \
category of complaint about money. It will be marked as made up.

Rules:
- Two or three plain sentences, at most {MAX_WORDS - 15} words in all, in the past tense.
- Tell what happened to one person, from that person's side. Use the name you are given.
- Show exactly the problem in the category, with one or two ordinary, concrete details.
- Never name a company, an app, a brand or a place. Say "a debt collector", "the bank", "the app".
- Don't say how common the problem is, how it ended, who was right, or what the law says.
- No advice, no feelings, no title, no quotation marks around the text.
"""


def write(client: httpx.Client, model: str, asked: dict[str, str]) -> str:
    reply = client.post(
        "/chat/completions",
        json={
            "model": model,
            "temperature": 0.7,
            "max_tokens": 200,
            "messages": [
                {"role": "system", "content": PROMPT},
                {"role": "user", "content": json.dumps(asked, indent=1)},
            ],
            "chat_template_kwargs": {"enable_thinking": False},
        },
    ).raise_for_status()
    return " ".join(reply.json()["choices"][0]["message"]["content"].split())


def draft_examples(
    con: duckdb.DuckDBPyConnection, data_dir: Path, client: httpx.Client, now: datetime
) -> dict[str, int]:
    """Put a made-up example on the desk for every pattern without one. A pattern whose example was
    sent back is drafted again, with the reason."""
    model = client.get("/models").raise_for_status().json()["data"][0]["id"]
    names = company_names(con)
    on_desk = {d["id"]: d for d in desk.drafts(data_dir)}
    counts = {"kept": 0, "drafted": 0, "rejected": 0}
    for i, row in enumerate(chosen(con, window(con))):
        label = (row["family"], row["issue"], row["sub_issue"])
        draft_id = f"{KIND}-{key(label)}"
        before = on_desk.get(draft_id)
        if before and before["state"] != desk.SENT_BACK:
            counts["kept"] += 1
            continue
        asked = {
            "product": row["family"],
            "category": row["issue"],
            "problem": row["sub_issue"] or row["issue"],
            "in other words": name(label),
            "the person's name": PEOPLE[i % len(PEOPLE)],
        }
        if before:
            asked["an earlier example was sent back because"] = before["decision"]["reason"]
        for _ in range(ATTEMPTS):
            text = write(client, model, asked)
            if faults(text, names):
                continue
            evidence = [f"[product] {row['family']}", f"[issue] {row['issue']}"]
            if row["sub_issue"]:
                evidence.append(f"[sub-issue] {row['sub_issue']}")
            # the desk refuses a text it already has, such as the one that was sent back
            if desk.add(data_dir, KIND, draft_id, name(label), text, evidence, model, now):
                counts["drafted"] += 1
                break
        else:
            counts["rejected"] += 1
    return counts
