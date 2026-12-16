"""A review of each week, written from Grumble's own numbers (#128).

Code works out the facts: how the daily runs went, the complaint counts for the newest week that is
complete enough to compare, what moved most, and the enforcement actions filed. Each fact is one
sentence with an id and a link. Code also picks the fact that matters most, by a fixed order: the
model was given that order at first and didn't keep to it (docs/weekly-review.md). A local open
model then writes a short review around that fact. It never sees anything but the facts.

The review is published without a person reading it first, so it must pass these checks:
- every sentence cites facts it was given;
- every number in a sentence is in the facts it cites;
- a sentence doesn't say "rose" when its facts say "fell", or the reverse.
A review that fails them three times is held back, and the page says so. The scorecard comes from
code alone, so it is shown either way. Every page says the text was written by an AI model.

One file per week is kept in the data folder's reviews/. A published review isn't rewritten;
a mistake found later is added to it as a correction (`grumble review --correct`).
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from statistics import fmean
from typing import Any

import duckdb
import httpx

from grumble import ops
from grumble.metrics import SemanticLayer
from grumble.summaries import NUMBER_WORD, WORDS

DEFAULT_ENDPOINT = "http://127.0.0.1:8009/v1"
ATTEMPTS = 3
SETTLED_AFTER = 21  # days until a day's count is 98-100% complete (forecast.py, docs/forecast.md)
BASELINE_WEEKS = 12  # the weeks before it that a week's count is compared with
UNUSUAL = 0.2  # a week this far from their average, up or down, counts as unusual
FILE = "reviews.json"
WEEK = timedelta(days=7)


# ---------------------------------------------------------------------------------------------
# 1. The facts


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def long_date(day: date) -> str:
    return f"{day:%B} {day.day}"


def span(start: date) -> str:
    return f"{long_date(start)} to {long_date(start + timedelta(days=6))}"


def change(now: float, before: float) -> str:
    """ "rose 4.2%", "fell 11.0%", "did not change"."""
    moved = (now - before) / before
    if abs(moved) < 0.0005:
        return "did not change"
    return f"{'rose' if moved > 0 else 'fell'} {abs(moved):.1%}"


def plural(n: int, word: str) -> str:
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def run_facts(week: date, history: Sequence[dict[str, Any]]) -> tuple[list[dict], list[dict]]:
    """How the week's daily runs went, and how old the site's data was when the week ended."""
    end = datetime.combine(week + WEEK, datetime.min.time(), UTC)
    start = end - WEEK
    finished = [(datetime.fromisoformat(r["finished_at"]).astimezone(UTC), r) for r in history]
    runs = [(at, r) for at, r in finished if start <= at < end]
    failed = [(at, r) for at, r in runs if r["status"] != "succeeded"]
    good = len(runs) - len(failed)
    text = (
        f"{good} of {plural(len(runs), 'pipeline run')} succeeded from {span(week)}, "
        f"and {len(failed)} failed."
    )
    if not runs:
        text = f"No pipeline run finished from {span(week)}."
    facts = [_fact("runs", text, "/status")]
    for n, (at, r) in enumerate(failed, 1):
        step = r["failed_step"]
        facts.append(
            _fact(
                f"failed_run_{n}",
                f"The run on {long_date(at.date())} failed at the {step} step.",
                "/status",
                rank=2,
            )
        )
    # a day with no run at all leaves no failed run behind, so look for the gap itself
    first = min((at.date() for at, _ in finished), default=week + WEEK)
    ran = {at.date() for at, _ in runs}
    days = [week + timedelta(days=n) for n in range(7)]
    missed = [d for d in days if d >= first and d not in ran]
    if missed:
        listed = ", ".join(long_date(d) for d in missed)
        facts.append(
            _fact("missed_days", f"No pipeline run finished on {listed}.", "/status", rank=3)
        )
    successes = [at for at, r in finished if r["status"] == "succeeded" and at < end]
    card = [
        _card("Pipeline runs that succeeded", f"{good} of {len(runs)}", not failed and not missed)
    ]
    if successes:
        hours = (end - max(successes)).total_seconds() / 3600
        stale = hours > ops.FRESHNESS_HOURS
        whole_days = int(hours // 24)
        facts.append(
            _fact(
                "freshness",
                f"The site's data was {'out of date' if stale else 'up to date'} when the week "
                f"ended: the last successful run was {plural(round(hours), 'hour')} earlier"
                + (f", or {plural(whole_days, 'day')}" if stale and whole_days else "")
                + f", and the limit is {ops.FRESHNESS_HOURS} hours.",
                "/status",
                rank=1 if stale else None,
            )
        )
        card.append(_card("Age of the data at the week's end", f"{round(hours)} hours", not stale))
    return facts, card


def complaint_facts(
    week: date, weekly: dict[date, dict[str, float]], families: dict[date, dict[str, int]]
) -> tuple[list[dict], list[dict]]:
    """The newest week whose counts are complete, against the week before and the usual range.

    weekly: {Monday: {"complaints", "timely"}}; families: {Monday: {product family: complaints}}."""
    settled = monday(week + timedelta(days=6 - SETTLED_AFTER) - timedelta(days=6))
    before = [settled - WEEK * n for n in range(1, BASELINE_WEEKS + 1)]
    if settled not in weekly or any(w not in weekly for w in before):
        return [], []
    now, last = weekly[settled], weekly[before[0]]
    count, usual = int(now["complaints"]), fmean(weekly[w]["complaints"] for w in before)
    away = (count - usual) / usual
    unusual = abs(away) > UNUSUAL
    facts = [
        _fact(
            "volume",
            f"The CFPB received {count:,} complaints from {span(settled)}, the newest week with "
            f"complete counts. Complaints {change(count, last['complaints'])} from the week "
            f"before, which had {int(last['complaints']):,}.",
            "/dashboard",
            rank=6,
        ),
        _fact(
            "usual_range",
            f"The {count:,} complaints from {span(settled)} are {abs(away):.0%} "
            f"{'above' if away > 0 else 'below'} the average of the {BASELINE_WEEKS} weeks before, "
            f"{usual:,.0f}. That is {'an unusual' if unusual else 'a usual'} week: more than "
            f"{UNUSUAL:.0%} away from the average counts as unusual.",
            "/dashboard",
            rank=4 if unusual else None,
        ),
    ]
    card = [
        _card(f"Complaints, {span(settled)}", f"{count:,}", not unusual),
        _card(f"Average of the {BASELINE_WEEKS} weeks before", f"{usual:,.0f}", None),
    ]
    moved = {
        f: families[settled].get(f, 0) - families[before[0]].get(f, 0)
        for f in families.get(settled, {}).keys() | families.get(before[0], {}).keys()
    }
    if moved:
        top = max(sorted(moved), key=lambda f: abs(moved[f]))
        then, here = families[before[0]].get(top, 0), families[settled].get(top, 0)
        if then and here != then:
            facts.append(
                _fact(
                    "largest_move",
                    f"The largest change by product was in {top}: complaints {change(here, then)}, "
                    f"from {then:,} to {here:,}.",
                    "/dashboard",
                )
            )
    timely, typical = now["timely"], fmean(weekly[w]["timely"] for w in before)
    facts.append(
        _fact(
            "on_time",
            f"Companies answered {timely:.1%} of that week's complaints on time. The average of "
            f"the {BASELINE_WEEKS} weeks before was {typical:.1%}.",
            "/dashboard",
        )
    )
    card.append(_card("Answered on time", f"{timely:.1%}", None))
    return facts, card


def action_facts(
    week: date, actions: Sequence[tuple[date, str, str]]
) -> tuple[list[dict], list[dict]]:
    """The CFPB enforcement actions filed in the week: (date filed, title, page)."""
    filed = [a for a in sorted(actions) if week <= a[0] < week + WEEK]
    if not filed:
        facts = [_fact("actions", "The CFPB filed no new enforcement actions.", "/#enforcement")]
    else:
        facts = [
            _fact(
                "actions",
                f"The CFPB filed {plural(len(filed), 'new enforcement action')} from {span(week)}.",
                "/#enforcement",
                rank=5,
            )
        ]
        facts += [
            _fact(
                f"action_{n}",
                f"The CFPB filed an enforcement action on {long_date(day)}: {title.rstrip('.')}.",
                url,
            )
            for n, (day, title, url) in enumerate(filed[:5], 1)
        ]
    return facts, [_card("New enforcement actions", str(len(filed)), None)]


def build(
    week: date,
    history: Sequence[dict[str, Any]],
    weekly: dict[date, dict[str, float]],
    families: dict[date, dict[str, int]],
    actions: Sequence[tuple[date, str, str]],
) -> dict[str, Any]:
    """Every fact the review may use, and the scorecard, for the week starting on `week`."""
    parts = [
        run_facts(week, history),
        complaint_facts(week, weekly, families),
        action_facts(week, actions),
    ]
    facts = [f for found, _ in parts for f in found]
    ranks = {f["id"]: f.pop("rank") for f in facts}
    return {
        "week_start": week.isoformat(),
        "week_end": (week + timedelta(days=6)).isoformat(),
        "facts": facts,
        "main": min(ranks, key=lambda i: ranks[i] or 99),
        "scorecard": [c for _, card in parts for c in card],
    }


def _fact(name: str, text: str, url: str, rank: int | None = None) -> dict[str, Any]:
    """rank: how much the fact matters, 1 first; None for one that is never the main point."""
    return {"id": name, "text": text, "url": url, "rank": rank}


def _card(label: str, value: str, ok: bool | None) -> dict[str, Any]:
    """ok: whether the value is as it should be; None when there is nothing to judge it by."""
    return {"label": label, "value": value, "ok": ok}


def from_warehouse(
    con: duckdb.DuckDBPyConnection, layer: SemanticLayer
) -> tuple[dict, dict, list[tuple[date, str, str]]]:
    """Weekly complaints and on-time rates, weekly complaints by product, enforcement actions."""

    def day(value: Any) -> date:
        return value.date() if isinstance(value, datetime) else value

    weekly = {
        day(r["metric_time__week"]): {
            "complaints": int(r["complaints"]),
            "timely": float(r["timely_response_rate"] or 0),
        }
        for r in layer.rows(["complaints", "timely_response_rate"], ["metric_time__week"])
    }
    families: dict[date, dict[str, int]] = {}
    for r in layer.rows(["complaints"], ["metric_time__week", "product__product_family"]):
        families.setdefault(day(r["metric_time__week"]), {})[r["product__product_family"]] = int(
            r["complaints"]
        )
    actions = con.sql(
        "select filed_on, action_title, url from gold.fct_enforcement_actions"
        " where filed_on is not null"
    ).fetchall()
    return weekly, families, actions


# ---------------------------------------------------------------------------------------------
# 2. The draft

PROMPT = """You write the weekly review for Grumble, a public data project that loads the US \
Consumer Financial Protection Bureau's complaint data every day. You are given the week's facts, \
each with an id.

The main fact is named below them: the headline is about that one.

Write:
- headline: one plain sentence about the main fact, at most 20 words, citing the facts it uses.
- points: two to four other sentences worth knowing, each citing the facts it uses.
- watch: one or two things to check next week because of these facts, each citing them.

Rules:
- Use only the facts. Copy every number and date exactly as written. Don't calculate new numbers.
- Every sentence lists the ids of all the facts it uses, in its facts field only: never write an
id in the text.
- Don't say something is the first, the highest or the longest unless a fact says so.
- Don't guess causes, and don't judge or rank companies. A complaint is not proof of wrongdoing.
- Plain words, whole sentences, no exclamation marks."""


def form_schema(ids: list[str]) -> dict[str, Any]:
    cited = {"type": "array", "items": {"type": "string", "enum": ids}, "minItems": 1}
    sentence = {
        "type": "object",
        "properties": {"text": {"type": "string"}, "facts": cited},
        "required": ["text", "facts"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {
            "headline": sentence,
            "points": {"type": "array", "items": sentence, "minItems": 2, "maxItems": 4},
            "watch": {"type": "array", "items": sentence, "minItems": 1, "maxItems": 2},
        },
        "required": ["headline", "points", "watch"],
        "additionalProperties": False,
    }


NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
UP = re.compile(r"\b(rose|rise|risen|rising|increas\w*|grew|higher|climb\w*)\b", re.IGNORECASE)
DOWN = re.compile(r"\b(fell|fall|fallen|falling|decreas\w*|declin\w*|dropp?\w*|lower)\b", re.I)


def numbers(text: str) -> set[str]:
    """Every number in the text, digits or words. "One" is left out: it is also a pronoun."""
    found = {n.replace(",", "") for n in NUMBER.findall(text)}
    return found | {
        str(WORDS.index(w.lower())) for w in NUMBER_WORD.findall(text) if w.lower() != "one"
    }


def problems(text: str, cited: Sequence[str]) -> list[str]:
    """What is wrong with one sentence, given the text of the facts it cites."""
    source = " ".join(cited)
    found = [f"number not in its facts: {n}" for n in sorted(numbers(text) - numbers(source))]
    for said, opposite, word in ((UP, DOWN, "rise"), (DOWN, UP, "fall")):
        if said.search(text) and opposite.search(source) and not said.search(source):
            found.append(f"says {word}, but its facts say the opposite")
    if "[" in text or "_" in text:
        found.append("a fact id is written in the text")
    if not text.strip():
        found.append("empty sentence")
    return found


def check(form: dict[str, Any], facts: Sequence[dict[str, str]], main: str) -> list[str]:
    """Every problem in a draft; an empty list means it can be published."""
    by_id = {f["id"]: f["text"] for f in facts}
    sentences: list[dict[str, Any]] = [form["headline"], *form["points"], *form["watch"]]
    found = []
    if main not in form["headline"]["facts"]:
        found.append("the headline doesn't cite the main fact")
    for s in sentences:
        unknown = [i for i in s["facts"] if i not in by_id]
        if unknown or not s["facts"]:
            found.append(f"cites no known fact: {s['text'][:60]}")
            continue
        found += problems(s["text"], [by_id[i] for i in s["facts"]])
    return found


def draft(built: dict[str, Any], client: httpx.Client, model: str) -> dict[str, Any]:
    """Write the review and check it, telling the model what was wrong, at most ATTEMPTS times."""
    facts, main = built["facts"], built["main"]
    shown = "\n".join(f"[{f['id']}] {f['text']}" for f in facts) + f"\n\nMain fact: {main}"
    messages = [{"role": "system", "content": PROMPT}, {"role": "user", "content": shown}]
    form: dict[str, Any] = {}
    wrong: list[str] = []
    for attempt in range(1, ATTEMPTS + 1):
        reply = client.post(
            "/chat/completions",
            json={
                "model": model,
                "temperature": 0,
                "max_tokens": 1200,
                "messages": messages,
                "chat_template_kwargs": {"enable_thinking": False},
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "review",
                        "schema": form_schema([f["id"] for f in facts]),
                    },
                },
            },
        ).raise_for_status()
        content = reply.json()["choices"][0]["message"]["content"]
        try:
            form = json.loads(content)
            wrong = check(form, facts, main)
        except json.JSONDecodeError, KeyError, TypeError:
            form, wrong = {}, ["the reply was not a complete review"]
        if not wrong:
            return {"status": "published", "problems": [], "attempts": attempt, **form}
        messages += [
            {"role": "assistant", "content": content},
            {
                "role": "user",
                "content": "Not accepted: " + "; ".join(wrong) + ". Write it again, fixing this.",
            },
        ]
    return {"status": "held", "problems": wrong, "attempts": ATTEMPTS, **form}


# ---------------------------------------------------------------------------------------------
# 3. The files


def due(history: Sequence[dict[str, Any]], folder: Path, today: date) -> list[date]:
    """The finished weeks since the first run that have no review yet, oldest first. A week in which
    nothing ran is one of them: that is when a reader most needs to be told."""
    if not history:
        return []
    week = monday(min(datetime.fromisoformat(r["finished_at"]).date() for r in history))
    found = []
    while week + WEEK <= today:
        if not (folder / f"{week.isoformat()}.json").exists():
            found.append(week)
        week += WEEK
    return found


def warehouse_ready(history: Sequence[dict[str, Any]]) -> bool:
    """Whether the warehouse holds tested data: dbt builds in place, so after a run whose build
    failed it can hold rows that failed a test. Such a run is followed by a good one or a wait."""
    tested = ops.STEPS[ops.STEPS.index("build") + 1 :]
    return bool(history) and (
        history[-1]["status"] == "succeeded" or history[-1]["failed_step"] in tested
    )


def save(folder: Path, review: dict[str, Any]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{review['week_start']}.json"
    path.write_text(json.dumps(review, indent=1, ensure_ascii=False) + "\n")
    return path


def write(
    week: date, built: dict[str, Any], folder: Path, client: httpx.Client, model: str, now: datetime
) -> dict[str, Any]:
    drafted = draft(built, client, model)
    review = {
        **built,
        **drafted,
        "model": model,
        "written_at": now.isoformat(timespec="seconds"),
        "corrections": [],
    }
    save(folder, review)
    return review


def correct(folder: Path, week: date, text: str, now: datetime) -> None:
    """Add a correction to a week's review; the review itself stays as it was published."""
    path = folder / f"{week.isoformat()}.json"
    review = json.loads(path.read_text())
    review["corrections"].append({"date": now.date().isoformat(), "text": text})
    save(folder, review)


def public(review: dict[str, Any]) -> dict[str, Any]:
    """A review as the site shows it. One that no longer passes its checks is held back, and a
    held one is published without its text."""
    ok = review["status"] == "published" and not check(review, review["facts"], review["main"])
    return {
        "week_start": review["week_start"],
        "week_end": review["week_end"],
        "written_at": review["written_at"],
        "model": review["model"],
        "scorecard": review["scorecard"],
        "facts": review["facts"],
        "main": review["main"],
        "text": {k: review[k] for k in ("headline", "points", "watch")} if ok else None,
        "corrections": review["corrections"],
    }


def render(folder: Path, out_dir: Path) -> Path:
    """Write every review, newest first, for the site."""
    files = sorted(folder.glob("????-??-??.json"), reverse=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / FILE
    reviews = [public(json.loads(p.read_text())) for p in files]
    target.write_text(json.dumps({"reviews": reviews}, indent=1, ensure_ascii=False) + "\n")
    return target
