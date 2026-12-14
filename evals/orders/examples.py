"""Build the examples table in docs/order-reading.md from a run and its verification.

uv run python evals/orders/examples.py . v2
"""

import json
import sys
from collections.abc import Callable
from pathlib import Path

NONE = "–"  # noqa: RUF001  an en dash: the order states none
UNVERIFIED = "†"  # a dagger: the verifier did not confirm the value


def money(n: int) -> str:
    if n >= 1_000_000:
        return f"${n / 1_000_000:,.1f}M".replace(".0M", "M")
    if n >= 1_000:
        return f"${n / 1_000:,.0f}K"
    return f"${n:,}"


def row(order: dict, record: dict, verified: dict[tuple[str, str], bool]) -> str:
    def show(field: str, value: object, text: str) -> str:
        return text if verified.get((field, str(value)), False) else text + UNVERIFIED

    def many(field: str) -> str:
        values = [show(field, e["value"], e["value"].replace("_", " ")) for e in record[field]]
        return ", ".join(values) or NONE

    def one(field: str, fmt: Callable[[int], str]) -> str:
        e = record[field]
        return show(field, e["value"], fmt(e["value"])) if e else NONE

    name = order["company"].replace("|", "/").strip()
    name = name if len(name) <= 48 else name[:45].rstrip(" ,") + "…"
    return (
        f"| {order['filed_on'][:4]} | [{name}]({order['url']}) | {many('laws')} | "
        f"{many('conduct')} | {one('civil_penalty_usd', money)} | {one('redress_usd', money)} | "
        f"{one('term_years', lambda y: f'{y} yr')} |"
    )


def main(repo: Path, version: str) -> None:
    evals = repo / "evals" / "orders"
    sample = json.loads((evals / "sample.json").read_text())["orders"]
    checks = json.loads((evals / "runs" / version / "verify.json").read_text())["orders"]
    print("| Year | Order | Laws | Conduct | Penalty | Redress | Term |")
    print("|---|---|---|---|---|---|---|")
    for order in sorted(sample, key=lambda o: o["filed_on"]):
        path = evals / "runs" / version / f"{order['slug']}.json"
        if not path.exists():
            continue
        verified = {
            (c["field"], str(c["value"])): c["verified"] for c in checks.get(order["slug"], [])
        }
        print(row(order, json.loads(path.read_text()), verified))


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
