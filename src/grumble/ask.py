"""Ask Grumble: plain-English questions answered through the semantic layer (#64).

A local open model does not write SQL. It fills in a small query form (`Query`): which metrics,
grouped by what, filtered how, in what order. Its reply is constrained to the form's JSON schema,
so it can only name metrics and dimensions the semantic layer defines. The code then:

1. turns a company the question names into the warehouse's exact company name (the largest
   company whose name contains it), and says which one it chose;
2. writes the filters in MetricFlow's syntax, with values checked and quoted;
3. asks MetricFlow for the SQL, from the same definitions the site uses, and runs it.

Every answer shows the form the model filled in, the company names it resolved and the SQL that
ran. A question the semantic layer cannot answer (a column it does not have, an opinion, a
forecast) should come back as `answerable: false` with a reason, not as a guess.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import duckdb
import httpx
from pydantic import BaseModel, Field

if TYPE_CHECKING:  # MetricFlow is slow to import; only the caller needs it
    from grumble.metrics import SemanticLayer

DEFAULT_ENDPOINT = "http://127.0.0.1:8009/v1"
# what the code checks in the model's form before running it, recorded with every score
FORM_CHECKS = ("wildcards", "grounding")
MAX_ROWS = 50

Metric = Literal[
    "complaints", "timely_response_rate", "credit_bureau_share", "credit_bureau_complaints"
]
Dimension = Literal[
    "year", "month", "state", "product_family", "product", "company", "submitted_via"
]

# the form's names, and MetricFlow's
GROUP_BY: dict[str, str] = {
    "year": "metric_time__year",
    "month": "metric_time__month",
    "state": "complaint__state",
    "product_family": "product__product_family",
    "product": "product__product_name",
    "company": "company__company_name",
    "submitted_via": "complaint__submitted_via",
}
FILTER_BY: dict[str, str] = {
    "state": "{{ Dimension('complaint__state') }}",
    "product_family": "{{ Dimension('product__product_family') }}",
    "product": "{{ Dimension('product__product_name') }}",
    "company": "{{ Dimension('company__company_name') }}",
    "submitted_via": "{{ Dimension('complaint__submitted_via') }}",
}
TIME = "{{ TimeDimension('metric_time', 'day') }}"


class Filter(BaseModel):
    """Keep only complaints whose dimension is one of the values."""

    dimension: Literal["state", "product_family", "product", "company", "submitted_via"]
    values: list[str] = Field(min_length=1, max_length=10)


class Query(BaseModel):
    """The form the model fills in for one question."""

    answerable: bool = Field(
        description="false when the metrics and dimensions below cannot answer the question"
    )
    reason: str = Field(default="", description="why not, when answerable is false")
    metrics: list[Metric] = Field(default_factory=list, max_length=4)
    group_by: list[Dimension] = Field(default_factory=list, max_length=3)
    filters: list[Filter] = Field(default_factory=list, max_length=5)
    start: date | None = Field(default=None, description="first day received, inclusive")
    end: date | None = Field(default=None, description="last day received, inclusive")
    order_by: Metric | Dimension | None = None
    descending: bool = True
    limit: int | None = Field(default=None, ge=1, le=MAX_ROWS)


@dataclass
class Answer:
    question: str
    query: Query
    rows: list[dict[str, Any]] = field(default_factory=list)
    companies: dict[str, str] = field(default_factory=dict)  # as named → as found
    notes: list[str] = field(default_factory=list)  # changes made to the model's form
    sql: str = ""
    error: str = ""
    seconds: float = 0.0


def quoted(value: str) -> str:
    """A SQL string literal."""
    return "'" + value.replace("'", "''") + "'"


def resolve_company(con: duckdb.DuckDBPyConnection, named: str) -> str | None:
    """The company with the most complaints whose name contains what the question called it."""
    found = con.execute(
        "select company_name from gold.dim_company where company_name ilike ?"
        " order by complaints_all_time desc limit 1",
        ["%" + named.strip() + "%"],
    ).fetchall()
    return found[0][0] if found else None


# words in a question that name a product family; a family filter needs one of them
FAMILY_WORDS: dict[str, tuple[str, ...]] = {
    "Bank accounts": ("bank account", "checking", "savings", "deposit"),
    "Credit cards": ("credit card", "card issuer"),
    "Credit reporting": ("credit report", "credit bureau", "credit score", "credit file"),
    "Debt collection": ("debt collect", "collector", "collection"),
    "Debt or credit management": (
        "debt management",
        "credit management",
        "debt relief",
        "debt settlement",
        "credit repair",
    ),
    "Money transfers and virtual currency": (
        "money transfer",
        "virtual currency",
        "crypto",
        "remittance",
        "wire transfer",
    ),
    "Mortgage": ("mortgage", "home loan"),
    "Other": ("other product",),
    "Payday, title and personal loans": ("payday", "title loan", "personal loan"),
    "Prepaid cards": ("prepaid",),
    "Student loans": ("student",),
    "Vehicle and consumer loans": ("vehicle", "auto loan", "car loan", "consumer loan"),
}
STATES = {
    "AL": "Alabama",
    "AK": "Alaska",
    "AZ": "Arizona",
    "AR": "Arkansas",
    "CA": "California",
    "CO": "Colorado",
    "CT": "Connecticut",
    "DE": "Delaware",
    "DC": "District of Columbia",
    "FL": "Florida",
    "GA": "Georgia",
    "HI": "Hawaii",
    "ID": "Idaho",
    "IL": "Illinois",
    "IN": "Indiana",
    "IA": "Iowa",
    "KS": "Kansas",
    "KY": "Kentucky",
    "LA": "Louisiana",
    "ME": "Maine",
    "MD": "Maryland",
    "MA": "Massachusetts",
    "MI": "Michigan",
    "MN": "Minnesota",
    "MS": "Mississippi",
    "MO": "Missouri",
    "MT": "Montana",
    "NE": "Nebraska",
    "NV": "Nevada",
    "NH": "New Hampshire",
    "NJ": "New Jersey",
    "NM": "New Mexico",
    "NY": "New York",
    "NC": "North Carolina",
    "ND": "North Dakota",
    "OH": "Ohio",
    "OK": "Oklahoma",
    "OR": "Oregon",
    "PA": "Pennsylvania",
    "PR": "Puerto Rico",
    "RI": "Rhode Island",
    "SC": "South Carolina",
    "SD": "South Dakota",
    "TN": "Tennessee",
    "TX": "Texas",
    "UT": "Utah",
    "VT": "Vermont",
    "VA": "Virginia",
    "WA": "Washington",
    "WV": "West Virginia",
    "WI": "Wisconsin",
    "WY": "Wyoming",
}
CHANNEL_WORDS = {"Postal mail": ("mail", "post"), "Web": ("web", "online", "website")}


def named_in(question: str, dimension: str, value: str) -> bool:
    """Whether the question itself names this filter value."""
    text = " " + question.lower() + " "
    v = value.strip()
    if dimension == "state":
        code = v.upper()
        # a code counts only in capitals: "in", "or" and "me" are words as well as states
        return code in re.findall(r"\b[A-Z]{2}\b", question) or (
            code in STATES and STATES[code].lower() in text
        )
    if dimension == "product_family":
        return any(w in text for w in FAMILY_WORDS.get(v, (v.lower(),)))
    if dimension == "submitted_via":
        return any(w in text for w in CHANNEL_WORDS.get(v, (v.lower(),)))
    # a company or a CFPB product name: its first word, as a word, in the question
    first = v.lower().split()[0].strip(".,") if v.split() else ""
    return len(first) > 1 and f"{first}" in text


def grounded(query: Query, question: str, notes: list[str]) -> Query:
    """The form without filter values the question never mentions (a model can invent them)."""
    kept = []
    for f in query.filters:
        values = [v for v in f.values if named_in(question, f.dimension, v)]
        if len(values) < len(f.values):
            dropped = [v for v in f.values if v not in values]
            notes.append(f"dropped a {f.dimension} filter the question does not name: {dropped}")
        if values:
            kept.append(f.model_copy(update={"values": values}))
    return query.model_copy(update={"filters": kept})


WILDCARDS = {"", "*", "%", "all", "any", "every", "all companies", "all states"}


def without_wildcards(query: Query, notes: list[str]) -> Query:
    """The form without filter values that mean "everything" (a model sometimes writes "*")."""
    kept = []
    for f in query.filters:
        values = [v for v in f.values if v.strip().lower() not in WILDCARDS]
        if len(values) < len(f.values):
            notes.append(f"ignored a {f.dimension} filter meaning any value: {f.values}")
        if values:
            kept.append(f.model_copy(update={"values": values}))
    return query.model_copy(update={"filters": kept})


def where(query: Query, companies: dict[str, str]) -> list[str]:
    """MetricFlow where-clauses for the form's filters and dates."""
    clauses = []
    for f in query.filters:
        values = [companies.get(v, v) if f.dimension == "company" else v for v in f.values]
        if f.dimension == "state":
            values = [v.strip().upper() for v in values]
        # nosec: dimensions come from a fixed map and every value is quoted by quoted()
        clauses.append(f"{FILTER_BY[f.dimension]} in ({', '.join(quoted(v) for v in values)})")
    if query.start:
        clauses.append(f"{TIME} >= {quoted(query.start.isoformat())}")
    if query.end:
        clauses.append(f"{TIME} <= {quoted(query.end.isoformat())}")
    return clauses


def run(
    layer: SemanticLayer,
    con: duckdb.DuckDBPyConnection,
    question: str,
    query: Query,
    max_rows: int | None = MAX_ROWS,
) -> Answer:
    """Resolve, compile and run a filled-in form."""
    answer = Answer(question, query)
    if not query.answerable or not query.metrics:
        return answer
    query = answer.query = grounded(without_wildcards(query, answer.notes), question, answer.notes)
    for f in query.filters:
        if f.dimension == "company":
            for named in f.values:
                if found := resolve_company(con, named):
                    answer.companies[named] = found
                else:
                    answer.error = f"no company named like {named!r}"
                    return answer
    group_by = [GROUP_BY[g] for g in query.group_by]
    order_by = []
    if query.order_by:
        name = GROUP_BY.get(query.order_by, query.order_by)
        if name not in group_by and name not in query.metrics:
            answer.error = f"cannot order by {query.order_by}: it is not in the answer"
            return answer
        order_by = [("-" if query.descending else "") + name]
    try:
        answer.sql = layer.sql(query.metrics, group_by, order_by, where(query, answer.companies))
        rows = layer.rows(query.metrics, group_by, order_by, where(query, answer.companies))
    except Exception as error:  # MetricFlow raises many kinds; the message is what to show
        answer.error = str(error).splitlines()[0][:300]
        return answer
    answer.rows = rows[: query.limit or max_rows]
    return answer


def choices(con: duckdb.DuckDBPyConnection) -> dict[str, list[str]]:
    """The values the prompt lists, so the model can use the exact spelling."""
    return {
        "product_family": [
            r[0]
            for r in con.sql(
                "select distinct product_family from gold.dim_product order by 1"
            ).fetchall()
        ],
        "submitted_via": [
            r[0]
            for r in con.sql(
                "select distinct submitted_via from gold.fct_complaints"
                " where submitted_via is not null order by 1"
            ).fetchall()
        ],
    }


def prompt(template: str, con: duckdb.DuckDBPyConnection) -> str:
    """The system prompt: the template with the data's date range and allowed values filled in."""
    [(first, last)] = con.sql(
        "select min(date_received), max(date_received) from gold.fct_complaints"
    ).fetchall()
    values = choices(con)
    return template.format(
        first=first,
        last=last,
        product_families="; ".join(values["product_family"]),
        submitted_via="; ".join(values["submitted_via"]),
    )


def fill(client: httpx.Client, model: str, system: str, question: str) -> Query:
    """The model's filled-in form for one question."""
    reply = client.post(
        "/chat/completions",
        json={
            "model": model,
            "temperature": 0,
            "max_tokens": 600,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": question},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "query", "schema": Query.model_json_schema()},
            },
            "chat_template_kwargs": {"enable_thinking": False},
        },
    ).raise_for_status()
    return Query.model_validate(json.loads(reply.json()["choices"][0]["message"]["content"]))


def ask(
    layer: SemanticLayer,
    con: duckdb.DuckDBPyConnection,
    client: httpx.Client,
    model: str,
    system: str,
    question: str,
) -> Answer:
    started = time.monotonic()
    try:
        query = fill(client, model, system, question)
    except (httpx.HTTPError, ValueError) as error:
        answer = Answer(question, Query(answerable=False), error=f"model: {error}"[:300])
    else:
        answer = run(layer, con, question, query)
    answer.seconds = round(time.monotonic() - started, 2)
    return answer


# scoring against questions with known answers


def normalised(rows: list[dict[str, Any]], columns: list[str]) -> list[tuple]:
    def value(v: Any) -> Any:
        if isinstance(v, float):
            return round(v, 6)
        if hasattr(v, "isoformat"):
            return v.isoformat()[:10]
        return v

    return [tuple(value(r.get(c)) for c in columns) for r in rows]


def mark(got: Answer, want: Answer, want_all: Answer | None = None) -> str:
    """right, wrong, refused (said it could not answer an answerable question), or
    rightly_refused / answered_unanswerable for the questions with no answer."""
    if not want.query.answerable:
        return "rightly_refused" if not got.query.answerable else "answered_unanswerable"
    if not got.query.answerable:
        return "refused"
    if got.error or not got.rows:
        return "wrong"
    columns = list(want.rows[0])
    if any(c not in got.rows[0] for c in columns):
        return "wrong"
    mine, theirs = normalised(got.rows, columns), normalised(want.rows, columns)
    ordered = want.query.order_by is not None and want.query.limit is not None
    if ordered:
        if len(mine) != len(theirs):
            return "wrong"
        # rows tied on the ordering value at the cut-off can come back in any order: the answer
        # is right if it has the same ordering values and every row is one of the full ranking's
        key = GROUP_BY.get(want.query.order_by or "", want.query.order_by or "")
        position = columns.index(key)
        everything = set(normalised((want_all or want).rows, columns))
        same_values = [r[position] for r in mine] == [r[position] for r in theirs]
        return "right" if same_values and all(r in everything for r in mine) else "wrong"
    return "right" if sorted(mine, key=repr) == sorted(theirs, key=repr) else "wrong"


def load_questions(path: Path) -> list[dict[str, Any]]:
    return json.loads(path.read_text())["questions"]


def tally(verdicts: list[str]) -> dict[str, Any]:
    answerable = [v for v in verdicts if v in ("right", "wrong", "refused")]
    unanswerable = [v for v in verdicts if v in ("rightly_refused", "answered_unanswerable")]
    return {
        "answerable": {
            "count": len(answerable),
            "right": answerable.count("right"),
            "wrong": answerable.count("wrong"),
            "refused": answerable.count("refused"),
        },
        "not_answerable": {
            "count": len(unanswerable),
            "refused": unanswerable.count("rightly_refused"),
        },
    }


def score_all(
    layer: SemanticLayer,
    con: duckdb.DuckDBPyConnection,
    client: httpx.Client,
    model: str,
    system: str,
    questions: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Every question asked, marked against what its reference form returns on this data."""
    details: list[dict[str, Any]] = []
    for spec in questions:
        want = run(layer, con, spec["question"], Query.model_validate(spec["reference"]))
        if want.error or want.notes:
            problem = want.error or "; ".join(want.notes)
            raise ValueError(f"question {spec['id']}: the reference fails: {problem}")
        everything = None
        if want.query.limit is not None:
            everything = run(
                layer,
                con,
                spec["question"],
                want.query.model_copy(update={"limit": None}),
                max_rows=None,
            )
        got = ask(layer, con, client, model, system, spec["question"])
        details.append(
            {
                "id": spec["id"],
                "set": spec.get("set", "development"),
                "question": spec["question"],
                "verdict": mark(got, want, everything),
                "form": got.query.model_dump(mode="json", exclude_defaults=True),
                "companies": got.companies,
                "notes": got.notes,
                "error": got.error,
                "rows": json.loads(json.dumps(got.rows[:10], default=str)),
                "seconds": got.seconds,
            }
        )
    summary: dict[str, Any] = {"questions": len(details)}
    for name in sorted({spec.get("set", "development") for spec in questions}):
        ids = {spec["id"] for spec in questions if spec.get("set", "development") == name}
        summary[name] = tally([d["verdict"] for d in details if d["id"] in ids])
    seconds = sorted(d["seconds"] for d in details)
    summary["median_seconds"] = seconds[len(seconds) // 2] if seconds else None
    return summary, details
