"""A written summary on each company page (#78).

A local open model writes two or three sentences for each company page, for readers who don't read
charts. It is given only that company's facts, already formatted, taken from the page itself:
complaints in total, from when, the busiest month, and the last 12 months against the 12 before.
The facts run to the end of the last complete month, so they change once a month, not every day.
Code writes the sentences on timely answers and on enforcement actions (`on_time`, `named_in`).

Every number in a summary is checked against the facts before it is kept: a summary with a number
that isn't one of them is written again (twice at most) or left out. The site build checks again:
a summary is published only while its facts are still the page's facts, and a published summary
with a number that doesn't match fails the build. The page shows it as written by an AI model,
with the site's caveat that a complaint is one person's account.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import httpx

DEFAULT_ENDPOINT = "http://127.0.0.1:8009/v1"
ATTEMPTS = 3
FILE = "companies.json"

NUMBER = re.compile(
    r"\$?\d[\d,]*(?:\.\d+)?(?:\s?(?:%|percent\b|million\b|billion\b))?", re.IGNORECASE
)


WORDS = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
    "twenty",
]
NUMBER_WORD = re.compile(r"\b(" + "|".join(WORDS) + r")\b", re.IGNORECASE)


def month_name(iso: str) -> str:
    return date.fromisoformat(iso[:10]).strftime("%B %Y")


def dollars(n: float) -> list[str]:
    """The ways a summary may write an amount of money."""
    forms = [f"${n:,.0f}"]
    if n >= 1_000_000_000:
        forms.append(f"${n / 1e9:.1f} billion".replace(".0 ", " "))
    elif n >= 1_000_000:
        forms.append(f"${n / 1e6:.1f} million".replace(".0 ", " "))
    return forms


def rate(share: float) -> str:
    """A whole percentage, without rounding up to "100%" or down to "0%"."""
    if 0.995 <= share < 1:
        return "more than 99%"
    if 0 < share < 0.005:
        return "less than 1%"
    return f"{share:.0%}"


def facts(page: dict[str, Any], before: str) -> dict[str, Any] | None:
    """The facts a summary may use, from complete months only (before `before`, YYYY-MM-01)."""
    months = [m for m in page["months"] if m["month"][:10] < before and m["complaints"] > 0]
    if not months:
        return None
    total = sum(m["complaints"] for m in months)
    peak = max(months, key=lambda m: m["complaints"])
    last = months[-1]["month"][:10]
    end = date.fromisoformat(before)
    year_ago = end.replace(year=end.year - 1).isoformat()
    two_years_ago = end.replace(year=end.year - 2).isoformat()
    recent = sum(m["complaints"] for m in months if m["month"][:10] >= year_ago)
    earlier = sum(m["complaints"] for m in months if two_years_ago <= m["month"][:10] < year_ago)
    return {
        "company": page["name"],
        "through": month_name(previous_month(before)),
        "complaints": f"{total:,}",
        "first_month_with_complaints": month_name(months[0]["month"]),
        "last_month_with_complaints": month_name(last),
        "busiest_month": month_name(peak["month"]),
        "busiest_month_complaints": f"{peak['complaints']:,}",
        "complaints_in_the_last_12_months": f"{recent:,}",
        "complaints_in_the_12_months_before": f"{earlier:,}",
    }


def previous_month(first_of_month: str) -> str:
    """The first day of the month before."""
    d = date.fromisoformat(first_of_month)
    earlier = d.replace(year=d.year - 1, month=12) if d.month == 1 else d.replace(month=d.month - 1)
    return earlier.isoformat()


def fingerprint(fact_set: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(fact_set, sort_keys=True).encode()).hexdigest()[:16]


def allowed(fact_set: dict[str, Any]) -> set[str]:
    """Every number the summary may contain, as text, in every form it may take."""
    out: set[str] = {"12"}  # "the last 12 months"

    def add(value: Any) -> None:
        if isinstance(value, dict):
            for v in value.values():
                add(v)
        elif isinstance(value, list):
            for v in value:
                add(v)
        elif isinstance(value, str):
            for token in NUMBER.findall(value):
                out.add(normal(token))
                if token.startswith("$"):
                    amount = float(token[1:].replace(",", ""))
                    out.update(normal(f) for f in dollars(amount))
                elif token.endswith("%"):
                    out.add(normal(token[:-1] + " percent"))

    add(fact_set)
    return out


def normal(token: str) -> str:
    t = token.lower().replace(" ", "")
    return t.replace("percent", "%")


def unmatched(text: str, fact_set: dict[str, Any]) -> list[str]:
    """Numbers in the text that are not among the facts."""
    ok = allowed(fact_set)
    digits = [t for t in NUMBER.findall(text) if normal(t.rstrip(".,")) not in ok]
    # "one" is also a pronoun ("one of the largest"); other number words must be facts
    words = [
        w
        for w in NUMBER_WORD.findall(text)
        if w.lower() != "one" and str(WORDS.index(w.lower())) not in ok
    ]
    return digits + words


PROMPT = """You write a short summary of one company's record in the US Consumer Financial \
Protection Bureau's complaint data, for a reader who doesn't read charts.

Rules:
- Two or three plain sentences, about 60 words in all.
- Use only the facts given. Copy every number exactly as it is written there.
- Say what the numbers are, not what they mean: no causes, no judgements of the company, no \
predictions, no advice.
- Complaints are "about" a company, never "against" it.
- Don't write "the company" when you can use its name, and don't add any other number.
"""


def neutral(text: str) -> str:
    """Complaints are about a company, and it has them: no "against", no "accumulated"."""
    return text.replace("complaints against", "complaints about").replace("has accumulated", "has")


def on_time(page: dict[str, Any], before: str) -> str | None:
    """The sentence on timely answers, for the whole period. Code writes it because a model put this
    rate beside the last 12 months' count, which the number check can't see."""
    answered = [m for m in page["months"] if m["month"][:10] < before and m["timely"] is not None]
    complaints = sum(m["complaints"] for m in answered)
    if not complaints:
        return None
    share = sum(m["timely"] * m["complaints"] for m in answered) / complaints
    return f"Over the whole period, the CFPB marked {rate(share)} of its answers as on time."


def named_in(actions: list[dict[str, Any]]) -> str | None:
    """The sentences on enforcement actions, written by code so that they say only what the CFPB's
    list says. No amounts: an action's amounts can belong to another company named in it."""
    if not actions:
        return None
    dates = list(dict.fromkeys(month_name(a["filed_on"]) for a in actions if a["filed_on"]))
    many = len(actions) > 1
    text = f"It was named in {len(actions)} CFPB enforcement action{'s' if many else ''}"
    if len(dates) == 1:
        text += f", filed in {dates[0]}"
    elif dates:
        text += f", filed from {dates[0]} to {dates[-1]}"
    closed = sum(a["closed"] for a in actions)
    if closed:
        which = (
            f"{closed} of them"
            if closed < len(actions)
            else (("both" if closed == 2 else "all") + " of them")
            if many
            else "it"
        )
        text += f". The CFPB now lists {which} as expired, terminated or dismissed"
    return text + "."


def write(client: httpx.Client, model: str, fact_set: dict[str, Any]) -> str:
    reply = client.post(
        "/chat/completions",
        json={
            "model": model,
            "temperature": 0.2,
            "max_tokens": 300,
            "messages": [
                {"role": "system", "content": PROMPT},
                {"role": "user", "content": json.dumps(fact_set, indent=1)},
            ],
            "chat_template_kwargs": {"enable_thinking": False},
        },
    ).raise_for_status()
    return neutral(" ".join(reply.json()["choices"][0]["message"]["content"].split()))


def run(
    pages: dict[str, dict[str, Any]], before: str, folder: Path, client: httpx.Client
) -> dict[str, int]:
    """Write a summary for every page whose facts changed since its last one; keep the rest."""
    path = folder / FILE
    kept: dict[str, Any] = json.loads(path.read_text()) if path.exists() else {}
    model = client.get("/models").raise_for_status().json()["data"][0]["id"]
    counts = {"unchanged": 0, "written": 0, "rejected": 0, "no_complaints": 0}
    out: dict[str, Any] = {}
    for slug, page in sorted(pages.items()):
        fact_set = facts(page, before)
        if fact_set is None:
            counts["no_complaints"] += 1
            continue
        key = fingerprint(fact_set)
        if slug in kept and kept[slug]["facts"] == key:
            out[slug] = kept[slug]
            counts["unchanged"] += 1
            continue
        for _ in range(ATTEMPTS):
            text = write(client, model, fact_set)
            if text and not unmatched(text, fact_set):
                out[slug] = {
                    "text": text,
                    "facts": key,
                    "through": fact_set["through"],
                    "model": model,
                    "written_at": datetime.now(UTC).isoformat(timespec="seconds"),
                }
                counts["written"] += 1
                break
        else:
            counts["rejected"] += 1
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1) + "\n")
    return counts


class SummaryMismatch(ValueError):
    pass


def attach(pages: dict[str, dict[str, Any]], before: str, folder: Path) -> int:
    """Add each page's summary while its facts are unchanged; fail on a number that isn't a fact.
    Returns how many pages got one."""
    path = folder / FILE
    written = json.loads(path.read_text()) if path.exists() else {}
    attached = 0
    for slug, page in pages.items():
        page["summary"] = None
        entry = written.get(slug)
        fact_set = facts(page, before)
        if not entry or fact_set is None or entry["facts"] != fingerprint(fact_set):
            continue  # no summary, or one written from older facts
        if wrong := unmatched(entry["text"], fact_set):
            raise SummaryMismatch(f"{slug}: numbers not in the facts: {wrong}")
        page["summary"] = {
            "text": neutral(entry["text"]),
            "by_code": " ".join(s for s in (on_time(page, before), named_in(page["actions"])) if s),
            "through": entry["through"],
            "model": entry["model"],
        }
        attached += 1
    return attached
