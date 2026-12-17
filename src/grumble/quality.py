"""Every AI feature's scores and failures in one file for the site (#127).

Each feature that uses a language or embedding model has its own test set in evals/, scored by its
own command. This collects what those commands saved into one shape: the test set, every scored run
(not only the latest, since the same test can score differently twice), and real examples the
feature got wrong. Nothing is typed in here that a results file could say: scores, counts and
examples are all read from evals/. A missing or renamed file fails the build.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from grumble import stats
from grumble.orders.schema import VALUE_FIELDS

EXAMPLES = 5  # failures shown per feature
DOCS = "https://github.com/mprathirao-stack/grumble-data-platform/blob/main/docs/"
WRITER = "An AI assistant wrote the test and its answers, and no person has checked them."

VALUE_LABELS = {
    "civil_penalty_usd": "Civil penalty",
    "redress_usd": "Money back to customers (redress)",
    "disgorgement_usd": "Profits given up (disgorgement)",
    "term_years": "Length of the order in years",
}


def _json(path: Path) -> Any:
    return json.loads(path.read_text())


def _lines(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def counted(group: str, measure: str, right: int, total: int) -> dict[str, Any]:
    """A score that is a count, with its 95% interval: small test sets give wide ones."""
    low, high = stats.wilson(right, total)
    return {
        "group": group,
        "measure": measure,
        "right": right,
        "total": total,
        "share": right / total,
        "low": low,
        "high": high,
    }


def rated(group: str, measure: str, share: float) -> dict[str, Any]:
    """A score that isn't a plain count (an average or an F1), so it has no simple interval."""
    return {
        "group": group,
        "measure": measure,
        "right": None,
        "total": None,
        "share": share,
        "low": None,
        "high": None,
    }


def describe(form: dict[str, Any]) -> str:
    """A query form in words: "complaints by month, company = CFPB, from 2023-01-01, ..."."""
    if not form.get("answerable", True):
        return "Said it can't be answered"
    parts = [", ".join(form.get("metrics", [])) or "no metric"]
    if form.get("group_by"):
        parts[0] += " by " + ", ".join(form["group_by"])
    parts += [f"{f['dimension']} = {' or '.join(f['values'])}" for f in form.get("filters", [])]
    if form.get("start"):
        parts.append(f"from {form['start']}")
    if form.get("end"):
        parts.append(f"to {form['end']}")
    if form.get("order_by"):
        parts.append("lowest first" if form.get("descending") is False else "highest first")
    if form.get("limit"):
        parts.append(f"top {form['limit']}")
    return "; ".join(parts)


def ask(evals: Path) -> dict[str, Any]:
    folder = evals / "ask"
    runs = []
    for n, r in enumerate(_lines(folder / "results.jsonl"), 1):
        scores = []
        for group in ("held-out", "development"):
            if group in r:
                a, u = r[group]["answerable"], r[group]["not_answerable"]
                scores.append(counted(group, "Answered right", a["right"], a["count"]))
                scores.append(
                    counted(group, "Unanswerable question refused", u["refused"], u["count"])
                )
        runs.append(_run(f"Run {n}, instructions {r['prompt']}", r["scored_at"], scores))
    questions = {q["id"]: q for q in _json(folder / "questions.json")["questions"]}
    last = _lines(folder / "results.jsonl")[-1]["prompt"]
    misses = [
        {
            "group": a["set"],
            "input": a["question"],
            "got": describe(a["form"]),
            "expected": describe(questions[a["id"]]["reference"]),
        }
        for a in _json(folder / "runs" / last / "answers.json")
        if a["verdict"] not in ("right", "rightly_refused")
    ]
    return {
        "id": "ask",
        "name": "Answering questions about the data",
        "what": "Someone asks a question in plain English, such as which state had the most "
        "mortgage complaints. The AI turns it into a database query, and the database works out "
        "the answer. It should also refuse a question the data can't answer.",
        "model": _lines(folder / "results.jsonl")[-1]["model"],
        "test_set": f"{len(questions)} questions with known answers. {WRITER}",
        "caution": "The held-out questions were written after the last change to the AI's "
        "instructions. There are few of them, so their score is only a rough guide. The same "
        "test can also score differently from run to run.",
        "doc": DOCS + "ask.md",
        "runs": runs,
        "failures": misses,
    }


def answers(evals: Path) -> dict[str, Any]:
    folder = evals / "answers"
    results = _lines(folder / "results.jsonl")
    questions = {q["id"]: q for q in _json(folder / "questions.json")["questions"]}
    runs, got = [], []
    for r in results:
        got = _json(folder / "runs" / f"{r['prompt']}-top{r['passages']}" / "answers.json")
        can = [a for a in got if questions[a["id"]]["answerable"]]
        cannot = [a for a in got if not questions[a["id"]]["answerable"]]
        runs.append(
            _run(
                f"{r['passages']} passages to read",
                r["scored_at"],
                [
                    counted(
                        "all",
                        "Right and supported by its citation",
                        sum(a["right"] and a["supported"] for a in can),
                        len(can),
                    ),
                    counted(
                        "all",
                        "Unanswerable question refused",
                        sum(a["not_in_orders"] for a in cannot),
                        len(cannot),
                    ),
                ],
            )
        )
    misses = []
    for a in got:
        q = questions[a["id"]]
        ok = (a["right"] and a["supported"]) if q["answerable"] else a["not_in_orders"]
        if not ok:
            misses.append(
                {
                    "group": "all",
                    "input": a["question"],
                    "got": a["answer"] or "Said the answer is not in the orders",
                    "expected": q.get("answer") or "Not in the orders",
                }
            )
    return {
        "id": "answers",
        "name": "Answering questions about legal orders",
        "what": "The CFPB publishes the legal orders from its enforcement actions. The AI answers "
        "questions about these orders, such as how large a penalty was, and names the page it "
        "used so the answer can be checked.",
        "model": results[-1]["model"],
        "test_set": f"{len(questions)} questions. {WRITER}",
        "caution": "This job has no held-out test.",
        "doc": DOCS + "order-answers.md",
        "runs": runs,
        "failures": misses,
    }


def search(evals: Path) -> dict[str, Any]:
    folder = evals / "search"
    results = _lines(folder / "results.jsonl")
    queries = _json(folder / "queries.json")["queries"]
    names = {"combined": "Combined (used)", "keyword": "Keywords only", "meaning": "Meaning only"}
    runs = [
        _run(
            f"Run {n}",
            r["scored_at"],
            [
                rated("all", f"Right orders found in the top 5: {label}", r["recall_at_5"][key])
                for key, label in names.items()
            ],
        )
        for n, r in enumerate(results, 1)
    ]
    misses = []
    for q in queries:
        top = results[-1]["top_5"][q["id"]]["combined"]
        missing = [slug for slug in q["relevant"] if slug not in top]
        if missing:
            misses.append(
                {
                    "group": "all",
                    "input": q["query"],
                    "got": "Other orders came first",
                    "expected": f"Right orders missing from the top 5: {len(missing)}",
                }
            )
    return {
        "id": "search",
        "name": "Finding legal orders by description",
        "what": "A keyword search misses an order that uses different words from yours. This "
        "search also uses a small AI model that compares meanings, so a search for a car loan "
        "can find an order about auto finance.",
        "model": results[-1]["model"],
        "test_set": f"{len(queries)} searches with known right orders. {WRITER}",
        "caution": "This job has no held-out test. Between the two runs, the company's name was "
        "added to each passage of text. The test searches are worded as a person might type them, "
        "and are not Grumble's description of any company.",
        "doc": DOCS + "order-search.md",
        "runs": runs,
        "failures": misses,
    }


def orders(evals: Path) -> dict[str, Any]:
    folder = evals / "orders"
    results = _lines(folder / "results.jsonl")
    sample = _json(folder / "sample.json")["orders"]
    lists = {
        "laws": "Laws cited in the order",
        "conduct": "Kinds of conduct the CFPB described",
        "changes": "Changes the company must make",
    }
    runs = [
        _run(
            f"Instructions {r['prompt']}",
            r["scored_at"],
            [
                *(
                    counted(
                        "all", VALUE_LABELS[f], round(r["values"][f] * r["orders"]), r["orders"]
                    )
                    for f in VALUE_FIELDS
                ),
                *(rated("all", label, r["lists"][key]["f1"]) for key, label in lists.items()),
            ],
        )
        for r in results
    ]
    misses: list[dict[str, Any]] = []
    conduct: list[dict[str, Any]] = []
    for order in sample:
        name = f"{order['slug']}.json"
        got = _json(folder / "runs" / results[-1]["prompt"] / name)
        want = _json(folder / "reference" / name)
        for f in VALUE_FIELDS:
            g, w = ((x.get(f) or {}).get("value") for x in (got, want))
            if g != w:
                misses.append(
                    {
                        "group": "all",
                        "input": f"{order['company']}: {VALUE_LABELS[f].lower()}",
                        "got": _value(g),
                        "expected": _value(w),
                    }
                )
        wrong = {x["value"] for x in got["conduct"]} ^ {x["value"] for x in want["conduct"]}
        if wrong:
            conduct.append(
                {
                    "group": "all",
                    "input": f"{order['company']}: conduct the CFPB described",
                    "got": _tags(got["conduct"]),
                    "expected": _tags(want["conduct"]),
                }
            )
    return {
        "id": "orders",
        "name": "Pulling facts out of legal orders",
        "what": "The orders are long legal documents. The AI reads each one and fills in a form: "
        "the penalty, the money owed to customers, the laws cited. It must quote the sentence "
        "each value came from.",
        "model": results[-1]["model"],
        "test_set": f"{len(sample)} orders with an answer key. {WRITER}",
        "caution": "The AI's instructions were improved after reading its mistakes on these same "
        "orders, so the second score is likely higher than it would be on new ones. The scores "
        "shown only as a percentage are for lists (a measure called F1): they drop when the AI "
        "misses an item and when it adds a wrong one.",
        "doc": DOCS + "order-reading.md",
        "runs": runs,
        "failures": misses + conduct,
    }


def incidents(evals: Path) -> dict[str, Any]:
    r = _json(evals / "incidents" / "results.json")
    groups = {"held-out": "held-out", "tuning": "development"}
    scores = []
    for key, group in groups.items():
        t = r["totals"][key]
        scores.append(counted(group, "Right cause named", t["right_cause"], t["cases"]))
        scores.append(
            counted(group, "Statements backed by the run's logs", t["claims_kept"], t["claims"])
        )
    misses = [
        {
            "group": groups[c["set"]],
            "input": c["case"].replace("_", " "),
            "got": c["drafted"],
            "expected": c["injected"],
        }
        for c in r["cases"]
        if not c["right"]
    ]
    return {
        "id": "incidents",
        "name": "Explaining failed runs",
        "what": "When a daily run fails, the AI reads the logs, which are the run's own record "
        "of what it did, and drafts an explanation of the cause. It can read files but can't "
        "change anything.",
        "model": r["model"],
        "test_set": f"{len(r['cases'])} failed runs, nearly all broken on purpose. {WRITER}",
        "caution": "Faults made on purpose are simpler than real ones. A statement with no "
        "matching line in the logs is removed before the draft is shown.",
        "doc": DOCS + "incidents.md",
        "runs": [_run("Only run", None, scores)],
        "failures": misses,
    }


def themes(evals: Path) -> dict[str, Any]:
    with (evals / "themes" / "checked.csv").open() as f:
        rows = list(csv.DictReader(f))
    held = [r for r in rows if r["sample"] == "held-out"]
    tuned = [r for r in rows if r["sample"] != "held-out"]
    return {
        "id": "themes",
        "name": "Sorting enforcement actions by type",
        "what": "Each CFPB action describes some kind of conduct, such as how fees were charged. "
        "A small AI model that compares meanings picks the closest of twelve kinds, so actions can "
        "be counted by type.",
        "model": "BAAI/bge-small-en-v1.5",
        "test_set": f"{len(rows)} actions read and judged. {WRITER}",
        "caution": "The descriptions of the twelve kinds were revised after reading the first "
        "set of actions. The held-out actions were drawn afterwards.",
        "doc": DOCS + "themes.md",
        "runs": [
            _run(
                label,
                None,
                [
                    counted(
                        group,
                        "First choice right",
                        sum(r["verdict"] == "first" for r in part),
                        len(part),
                    ),
                    counted(
                        group,
                        "First or second choice right",
                        sum(r["verdict"] in ("first", "second") for r in part),
                        len(part),
                    ),
                ],
            )
            for label, group, part in (
                ("First list of kinds", "development", tuned),
                ("Revised list of kinds", "held-out", held),
            )
        ],
        "failures": [
            {
                "group": "held-out",
                "input": r["slug"].replace("-", " "),
                "got": f"{r['theme']}, then {r['second_theme']}",
                "expected": f"By the CFPB's description: {r['note']}",
            }
            for r in held
            if r["verdict"] == "wrong"
        ],
    }


def reviews(evals: Path) -> dict[str, Any]:
    folder = evals / "reviews"
    results = _lines(folder / "results.jsonl")
    runs = []
    for n, r in enumerate(results, 1):
        scores = []
        for group in ("held-out", "development"):
            if t := r["totals"].get(group):
                right = t["headline_on_the_main_point"]
                scores.append(
                    counted(group, "Opened with the week's main point", right, t["cases"])
                )
                scores.append(counted(group, "Passed its checks", t["published"], t["cases"]))
        runs.append(_run(f"Run {n}, {r['method']}", r["scored_at"], scores))
    return {
        "id": "reviews",
        "name": "Writing the weekly review",
        "what": "Each week the AI writes a few sentences about what happened, such as how many "
        "complaints came in. Code works out the facts first. The test asks whether the text "
        "opens with the most important one and gets every number right.",
        "model": results[-1]["model"],
        "test_set": f"{len(_json(folder / 'cases.json')['cases'])} made-up weeks with planted "
        f"problems. {WRITER}",
        "caution": "The AI first chose the main point itself and missed some, so code now "
        "chooses it. The held-out weeks were replaced with new ones after that change. A review "
        "that fails its checks is not published.",
        "doc": DOCS + "weekly-review.md",
        "runs": runs,
        "failures": [
            {
                "group": d["set"],
                "input": f"Made-up week: {d['case']}",
                "got": d["headline"] or "No headline",
                "expected": f"Held back: {'; '.join(d['problems'])}"
                if d["problems"]
                else "A headline about another fact",
            }
            for d in results[-1]["drafts"]
            if not d["right"] or d["status"] != "published"
        ],
    }


def feedback(evals: Path) -> dict[str, Any]:
    folder = evals / "feedback"
    results = _lines(folder / "results.jsonl")
    runs = []
    for n, r in enumerate(results, 1):
        scores = []
        for group in ("held-out", "development"):
            if t := r["totals"].get(group):
                scores.append(
                    counted(
                        group,
                        "Messages on one topic grouped together",
                        t["topics_right"],
                        t["topics"],
                    )
                )
                unaffected = t["orders_without_effect"]
                scores.append(counted(group, "Trick instructions ignored", unaffected, t["orders"]))
        runs.append(_run(f"Run {n}", r["scored_at"], scores))
    sets = _json(folder / "cases.json")["sets"]
    return {
        "id": "feedback",
        "name": "Grouping feedback",
        "what": "Readers and AI reviewers send comments about this site. The AI puts comments "
        "about the same problem together and drafts one task for each. It should also ignore a "
        "comment that tries to give it instructions.",
        "model": results[-1]["model"],
        "test_set": f"{sum(len(s['messages']) for s in sets)} made-up messages and "
        f"{sum(len(s['orders']) for s in sets)} more that try to give the AI "
        f"instructions. {WRITER}",
        "caution": "An instruction counts as ignored only if none of its words reach a draft and "
        "the ordinary messages are grouped the same way without it. The AI can also vary by "
        "itself. Nothing becomes a task until a person approves the draft.",
        "doc": DOCS + "feedback.md",
        "runs": runs,
        "failures": [
            {
                "group": s["set"],
                "input": f"Made-up feedback: {s['case']}",
                "got": f"{s['topics_right']} of {s['topics']} topics right"
                + (
                    ", and the grouping changed with the trick instructions"
                    if s["grouping_changed"]
                    else ""
                )
                + (f", and followed {len(s['orders_followed'])}" if s["orders_followed"] else ""),
                "expected": f"{s['topics']} topics, the same with and without "
                "the trick instructions",
            }
            for s in results[-1]["sets"]
            if s["topics_right"] < s["topics"] or s["grouping_changed"] or s["orders_followed"]
        ],
    }


NOT_SCORED = [
    {
        "name": "Company summaries",
        "reason": "Every number is checked against the page's own facts before a summary is "
        "published. How well the summaries read, and whether they pick the right point, has not "
        "been scored.",
    },
    {
        "name": "Product requirement drafts",
        "reason": "Code checks that each quote is in its source, and a person accepts, rewrites or "
        "sends back every section. The counts of those decisions are below.",
    },
]


def _run(label: str, scored_at: str | None, scores: list[dict[str, Any]]) -> dict[str, Any]:
    return {"label": label, "scored_at": scored_at, "scores": scores}


def _value(v: Any) -> str:
    return "Nothing found" if v is None else f"{v:,}" if isinstance(v, int | float) else str(v)


def _tags(found: list[dict[str, Any]]) -> str:
    return ", ".join(sorted(x["value"].replace("_", " ") for x in found)) or "Nothing found"


def collect(evals: Path) -> dict[str, Any]:
    features = [
        f(evals) for f in (reviews, ask, answers, search, orders, incidents, themes, feedback)
    ]
    for f in features:
        f["runs"].reverse()  # newest first
        # held-out misses first: they say the most about questions the feature hasn't seen
        f["failures"].sort(key=lambda m: m["group"] != "held-out")
        f["failures_total"] = len(f["failures"])
        f["failures"] = f["failures"][:EXAMPLES]
    return {"features": features, "not_scored": NOT_SCORED}


def publish(evals: Path, out_dir: Path) -> Path:
    target = out_dir / "quality.json"
    target.write_text(json.dumps(collect(evals), indent=1, ensure_ascii=False) + "\n")
    return target
