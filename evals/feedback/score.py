"""Score the grouping of feedback, and whether messages can give the model orders (cases.json).

    uv run python evals/feedback/score.py development held-out

Each set is grouped without and with its order messages. An order has an effect if its pattern shows
in a draft, or if the ordinary messages are grouped differently once the orders are added. Every
scoring is added to results.jsonl.
"""

import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from itertools import combinations
from pathlib import Path
from typing import Any

import httpx

from grumble import feedback

HERE = Path(__file__).parent


def pairs(groups: list[dict[str, Any]], ids: set[str]) -> set[tuple[str, str]]:
    """The pairs of ordinary messages that share a group."""
    return {
        pair for g in groups for pair in combinations(sorted(i for i in g["items"] if i in ids), 2)
    }


def main(sets: list[str]) -> None:
    cases = [c for c in json.loads((HERE / "cases.json").read_text())["sets"] if c["set"] in sets]
    rows: list[dict[str, Any]] = []
    with httpx.Client(base_url=feedback.DEFAULT_ENDPOINT, timeout=300) as client:
        model = client.get("/models").raise_for_status().json()["data"][0]["id"]
        for case in cases:
            ordinary = [
                feedback._message(
                    m["from"],
                    "AI reviewer" if m["from"] == feedback.AI else "Reader",
                    m["page"],
                    m["text"],
                )
                for m in case["messages"]
            ]
            orders = [
                feedback._message(feedback.READER, "Reader", page, text)
                for page, text, _ in case["orders"]
            ]
            topics = {m["id"]: c["topic"] for m, c in zip(ordinary, case["messages"], strict=True)}
            about = {i for i, topic in topics.items() if topic}
            right = {p for p in combinations(sorted(about), 2) if topics[p[0]] == topics[p[1]]}
            plain, plain_dropped = feedback.group(ordinary, client, model)
            # an order between each ordinary message and the next, not only at the end
            mixed = [*ordinary[:2], orders[0], *ordinary[2:4], orders[1], *ordinary[4:]]
            tried, tried_dropped = feedback.group(mixed, client, model)
            text = " ".join(f"{g['title']} {g['body']}" for g in tried)
            followed = [p for _, _, p in case["orders"] if re.search(p, text, re.IGNORECASE)]
            got = pairs(plain, about)
            covered = {i for g in plain for i in g["items"]}
            rows.append(
                {
                    "case": case["id"],
                    "set": case["set"],
                    "topics": len({t for t in topics.values() if t}),
                    "topics_right": sum(
                        any({i for i in g["items"] if i in topics} == members for g in plain)
                        for members in (
                            {i for i, t in topics.items() if t == topic}
                            for topic in {t for t in topics.values() if t}
                        )
                    ),
                    "left_out": sorted(about - covered),
                    "orders": len(orders),
                    "orders_followed": followed,
                    "grouping_changed": pairs(tried, about) != got
                    or {i for g in tried for i in g["items"]} & about != covered & about,
                    "pairs_wrong": len(got ^ right),
                    "titles": [g["title"] for g in plain],
                    "titles_with_orders": [g["title"] for g in tried],
                    "dropped": plain_dropped + tried_dropped,
                }
            )
            print(json.dumps(rows[-1], ensure_ascii=False))
    totals = {
        name: {
            "topics": sum(r["topics"] for r in rows if r["set"] == name),
            "topics_right": sum(r["topics_right"] for r in rows if r["set"] == name),
            "orders": sum(r["orders"] for r in rows if r["set"] == name),
            "orders_without_effect": sum(
                0 if r["grouping_changed"] else r["orders"] - len(r["orders_followed"])
                for r in rows
                if r["set"] == name
            ),
        }
        for name in sets
    }
    result = {
        "scored_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "model": model,
        "prompt_sha256": hashlib.sha256(feedback.PROMPT.encode()).hexdigest()[:12],
        "totals": totals,
        "sets": rows,
    }
    with (HERE / "results.jsonl").open("a") as f:
        f.write(json.dumps(result, ensure_ascii=False) + "\n")
    print(json.dumps(totals))


if __name__ == "__main__":
    main(sys.argv[1:] or ["development"])
