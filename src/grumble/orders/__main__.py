"""Reading the enforcement orders (#62): `uv run python -m grumble.orders <command>`.

sample           draw the evaluation sample and fetch its orders (evals/orders/sample.json)
check FILE...    validate records and say which quotes are not in the order
"""

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from grumble import paths
from grumble.orders import documents, evidence
from grumble.orders.schema import OrderRecord

EVALS = paths.PROJECT_ROOT / "evals" / "orders"
ORDERS = paths.PROJECT_ROOT / "data" / "raw" / "enforcement-orders"


def newest_enforcement_copy() -> Path:
    return sorted((paths.PROJECT_ROOT / "data" / "bronze" / "enforcement").glob("????-??-??"))[-1]


def cmd_sample() -> int:
    copy = newest_enforcement_copy()
    orders = [o for a in documents.read_actions(copy) if (o := documents.choose_order(a))]
    chosen, passed_over = documents.sample(orders, ORDERS)
    rows = []
    for o in chosen:
        meta = json.loads((ORDERS / o.slug / "meta.json").read_text())
        rows.append(
            {k: meta[k] for k in ("slug", "company", "filed_on", "title", "url", "sha256", "pages")}
        )
        pages = documents.load_pages(ORDERS, o.slug)
        text = "".join(f"\n=== page {i} ===\n{p}" for i, p in enumerate(pages, 1))
        (ORDERS / o.slug / "text.md").write_text(text)
    out = {
        "source_copy": copy.name,
        "seed": documents.SAMPLE_SEED,
        "orders": rows,
        "passed_over": [{"slug": o.slug, "url": o.url} for o in passed_over],
    }
    (EVALS / "sample.json").write_text(json.dumps(out, indent=2) + "\n")
    print(f"sample: {len(rows)} orders from the copy of {copy.name}")
    print(f"passed over as unreadable: {len(passed_over)}")
    return 0


def cmd_check(files: list[Path]) -> int:
    bad = 0
    for file in files:
        slug = file.stem
        try:
            record = OrderRecord.model_validate_json(file.read_text())
        except ValidationError as error:
            print(f"{slug}: not a valid record\n{error}")
            bad += 1
            continue
        missing = evidence.unsupported(record, documents.load_pages(ORDERS, slug))
        if missing:
            bad += 1
            print(f"{slug}: quote not found for " + "; ".join(missing))
        else:
            print(f"{slug}: ok")
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m grumble.orders")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("sample", help="draw the evaluation sample and fetch its orders")
    check = sub.add_parser("check", help="validate records and check their quotes")
    check.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args(argv)
    if args.command == "sample":
        return cmd_sample()
    return cmd_check(args.files)


if __name__ == "__main__":
    sys.exit(main())
