"""Command line for the pipeline steps: `uv run cfpb <step>`."""

import argparse
import sys

from cfpb_lakehouse import paths
from cfpb_lakehouse.ingest import bronze, bulk


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cfpb", description=__doc__)
    sub = parser.add_subparsers(dest="step", required=True)
    sub.add_parser("fetch", help="download the bulk file if the CFPB published a new one")
    sub.add_parser("bronze", help="land the newest raw snapshot as bronze Parquet")
    args = parser.parse_args(argv)

    if args.step == "fetch":
        manifest = bulk.fetch(paths.RAW_BULK)
        if manifest is None:
            print("bulk file unchanged; nothing to download")
        else:
            print(f"downloaded snapshot {manifest.snapshot_date}: {manifest.bytes:,} bytes")
    elif args.step == "bronze":
        snapshots = sorted(p.parent for p in paths.RAW_BULK.glob("*/manifest.json"))
        if not snapshots:
            print("no raw snapshot yet; run `cfpb fetch` first", file=sys.stderr)
            return 1
        paths.BRONZE.mkdir(parents=True, exist_ok=True)
        result = bronze.load_snapshot(snapshots[-1], paths.BRONZE)
        print(f"bronze: {result.rows:,} rows -> {result.path}")
        if result.new_columns:
            print(f"warning: new columns upstream: {result.new_columns}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
