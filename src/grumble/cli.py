"""Command line for the pipeline steps: `uv run grumble <step>`."""

import argparse
import sys
from datetime import date

from grumble import paths, publish
from grumble.ingest import api, archive, bronze, bulk


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grumble", description=__doc__)
    sub = parser.add_subparsers(dest="step", required=True)
    sub.add_parser("fetch", help="download the bulk file if the CFPB published a new one")
    backfill = sub.add_parser(
        "backfill", help="download past bulk files from the Internet Archive (closest capture)"
    )
    backfill.add_argument("days", nargs="*", type=date.fromisoformat, help="YYYY-MM-DD ...")
    backfill.add_argument("--list", action="store_true", help="list the captures and stop")
    bronze_cmd = sub.add_parser("bronze", help="land raw snapshots as bronze Parquet")
    bronze_cmd.add_argument("--all", action="store_true", help="every snapshot not yet in bronze")
    sub.add_parser("api", help="pull the last 30 days of complaints from the CFPB API (dlt)")
    sub.add_parser("publish", help="write the small gold files the web app reads")
    args = parser.parse_args(argv)

    if args.step == "fetch":
        manifest = bulk.fetch(paths.RAW_BULK)
        if manifest is None:
            print("bulk file unchanged; nothing to download")
        else:
            print(f"downloaded snapshot {manifest.snapshot_date}: {manifest.bytes:,} bytes")
    elif args.step == "backfill":
        with archive.client() as client:
            captures = archive.list_captures(client)
            if args.list or not args.days:
                for c in captures:
                    print(f"{c.day}  {c.length / 1e6:8.0f} MB  {c.timestamp}")
                return 0
            for capture in archive.pick(captures, args.days):
                print(
                    f"capture {capture.timestamp} ({capture.length / 1e6:.0f} MB) ...", flush=True
                )
                manifest = archive.fetch_capture(capture, paths.RAW_BULK, client)
                if manifest is None:
                    print("  already on disk")
                else:
                    print(f"  snapshot {manifest.snapshot_date}: {manifest.bytes:,} bytes")
    elif args.step == "bronze":
        snapshots = sorted(p.parent for p in paths.RAW_BULK.glob("*/manifest.json"))
        if not snapshots:
            print("no raw snapshot yet; run `grumble fetch` first", file=sys.stderr)
            return 1
        paths.BRONZE.mkdir(parents=True, exist_ok=True)
        # A snapshot counts as done only when its Parquet file exists (not just its folder).
        done = {
            p.parent.name.removeprefix("snapshot_date=")
            for p in paths.BRONZE.glob("complaints/*/complaints.parquet")
        }
        todo = [s for s in snapshots if s.name not in done] if args.all else snapshots[-1:]
        for snapshot in todo:
            result = bronze.load_snapshot(snapshot, paths.BRONZE)
            print(f"bronze: {result.rows:,} rows -> {result.path}")
            if result.new_columns:
                print(f"note: columns beyond today's 15: {result.new_columns}", file=sys.stderr)
    elif args.step == "api":
        info = api.run(paths.WAREHOUSE, paths.DLT_STATE)
        print(info)
    elif args.step == "publish":
        for path in publish.publish(
            paths.WAREHOUSE, paths.DBT_TARGET, paths.RAW_BULK, paths.WEB_DATA
        ):
            print(
                f"published {path.relative_to(paths.PROJECT_ROOT)} ({path.stat().st_size:,} bytes)"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
