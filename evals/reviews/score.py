"""Score the weekly review on weeks with planted problems (cases.json).

    uv run python evals/reviews/score.py development
    uv run python evals/reviews/score.py development held-out

Each case goes through the same code as a real week. Every scoring is added to results.jsonl, with
the prompt's hash and every draft, so a later run never replaces an earlier one.
"""

import hashlib
import json
import re
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from grumble import review

HERE = Path(__file__).parent
WEEK = date(2026, 12, 7)
USUAL = 150_000


def built(case: dict[str, Any]) -> dict[str, Any]:
    """The case's facts, made by the same code as a real week's."""
    failed, missing = case.get("failed", {}), case.get("missing", [])
    history = []
    for n in range(-21, 7):
        if n in missing:
            continue
        at = datetime.combine(WEEK + timedelta(days=n), datetime.min.time(), UTC).replace(hour=12)
        step = failed.get(str(n))
        history.append(
            {
                "finished_at": at.isoformat(),
                "status": "failed" if step else "succeeded",
                "failed_step": step,
            }
        )
    settled = WEEK - timedelta(days=21)
    weekly, families = {}, {}
    for n in range(review.BASELINE_WEEKS + 1):
        # the earlier weeks vary by up to 3%, as real ones do
        share = case.get("volume", 1.0) if n == 0 else 1 + ((n * 7) % 7 - 3 + n % 4) / 100
        count = round(USUAL * share)
        week = settled - timedelta(weeks=n)
        weekly[week] = {"complaints": count, "timely": 0.996 + n % 3 / 1000}
        credit = round(count * 0.9)
        families[week] = {"Credit reporting": credit, "Debt collection": count - credit}
    actions = [
        (WEEK + timedelta(days=d), title, "https://www.consumerfinance.gov/enforcement/actions/")
        for d, title in case.get("actions", [])
    ]
    return review.build(WEEK, history, weekly, families, actions)


def main(sets: list[str]) -> None:
    cases = [c for c in json.loads((HERE / "cases.json").read_text())["cases"] if c["set"] in sets]
    drafts: list[dict[str, Any]] = []
    with httpx.Client(base_url=review.DEFAULT_ENDPOINT, timeout=180) as client:
        model = client.get("/models").raise_for_status().json()["data"][0]["id"]
        for case in cases:
            week = built(case)
            if week["main"] != case["main"]:
                raise SystemExit(f"{case['id']}: code put {week['main']} first, not {case['main']}")
            got = review.draft(week, client, model)
            headline = got.get("headline", {}).get("text", "")
            right = all(re.search(p, headline, re.IGNORECASE) for p in case["says"])
            drafts.append(
                {
                    "case": case["id"],
                    "set": case["set"],
                    "main": case["main"],
                    "right": right,
                    "status": got["status"],
                    "attempts": got["attempts"],
                    "problems": got["problems"],
                    "headline": headline,
                }
            )
            print(f"{'ok ' if right else 'MISS'} {case['id']}: {drafts[-1]}")
    totals = {}
    for name in sets:
        part = [d for d in drafts if d["set"] == name]
        totals[name] = {
            "cases": len(part),
            "headline_on_the_main_point": sum(d["right"] for d in part),
            "published": sum(d["status"] == "published" for d in part),
        }
    result = {
        "method": "code chose the main point",
        "scored_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "model": model,
        "prompt_sha256": hashlib.sha256(review.PROMPT.encode()).hexdigest()[:12],
        "totals": totals,
        "drafts": drafts,
    }
    with (HERE / "results.jsonl").open("a") as f:
        f.write(json.dumps(result, ensure_ascii=False) + "\n")
    print(json.dumps(totals))


if __name__ == "__main__":
    main(sys.argv[1:] or ["development"])
