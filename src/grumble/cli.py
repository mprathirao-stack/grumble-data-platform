"""Command line for the pipeline steps: `uv run grumble <step>`."""

import argparse
import json
import os
import sys
from datetime import UTC, date, datetime
from pathlib import Path

import duckdb

from grumble import (
    ask,
    brief,
    company_links,
    desk,
    devcopy,
    drive,
    feedback,
    incident,
    lake,
    late_response,
    match,
    ops,
    paths,
    patterns,
    prd,
    propose,
    publish,
    report,
    restore,
    review,
    scoring,
    segments,
    summaries,
    themes,
    tracking,
)
from grumble.ingest import api, archive, bronze, bulk, census, check, enforcement, fdic, outage

ASK_EVALS = paths.PROJECT_ROOT / "evals" / "ask"


def bulk_missing(step: str, error: str) -> int:
    """The bulk file is missing: record it and go on, or fail once it has been too long (D42)."""
    record = outage.note(paths.DATA_DIR, error)  # raises TooLong after the grace period
    kept = check.current(paths.CHECK)
    print(
        f"{step}: WARNING the CFPB bulk file is unavailable ({error}), since"
        f" {record['since'][:10]}; going on with the stored copies"
        + (f" (the check copy of {kept.parent.name.split('=')[1]})" if kept else "")
        + f" and the API. Runs fail if it is still missing after {record['grace_days']} days."
    )
    return 0


def run_incident(args: argparse.Namespace) -> int:
    """Draft an incident note for a failed run and put it on the status page. Never fails the
    run: the status step has already marked it, and without a model the page simply has no draft."""
    import httpx

    run = ops.summarize(paths.DATA_DIR, args.run_id, datetime.now(UTC))
    if run["status"] == "succeeded":
        print("incident: the run succeeded; nothing to draft")
        return 0
    bundle = incident.collect(
        paths.DATA_DIR, args.run_id, args.airflow_logs, paths.DBT_TARGET / "run_results.json"
    )
    try:
        with httpx.Client(base_url=args.endpoint, timeout=180) as client:
            drafted = incident.draft(bundle, client)
    except httpx.HTTPError as error:
        print(f"incident: skipped, no model answered ({type(error).__name__})")
        return 0
    ops.incident_file(paths.DATA_DIR, args.run_id).write_text(
        json.dumps(drafted.as_json(), indent=1) + "\n"
    )
    desk.add_incidents(paths.DATA_DIR)  # for a person to confirm, fix or send back (#129)
    ops.render_status(paths.DATA_DIR, paths.WEB_DATA, datetime.now(UTC))
    print(
        f"incident: drafted ({drafted.cause}; {len(drafted.claims)} claims kept,"
        f" {drafted.dropped_claims} dropped; tools {', '.join(drafted.tool_calls)})"
    )
    return 0


def run_review(args: argparse.Namespace) -> int:
    """Write the review of every finished week that has none, and the site's reviews.json. Never
    fails the run: without a model the week waits for the next run."""
    import httpx

    from grumble import metrics

    now = datetime.now(UTC)
    if args.correct:
        week, text = args.correct
        review.correct(paths.REVIEWS, date.fromisoformat(week), text, now)
        print(f"review: correction added to the week of {week}")
    history = ops._history(paths.DATA_DIR)
    weeks = review.due(history, paths.REVIEWS, now.date())
    if weeks and not review.warehouse_ready(history):
        print("review: waiting for a run whose data passed its tests")
        weeks = []
    try:
        if weeks:
            with duckdb.connect(str(paths.WAREHOUSE), read_only=True) as con:
                layer = metrics.SemanticLayer(paths.DBT_TARGET / "semantic_manifest.json", con)
                numbers = review.from_warehouse(con, layer)
            with httpx.Client(base_url=args.endpoint, timeout=180) as client:
                model = client.get("/models").raise_for_status().json()["data"][0]["id"]
                for week in weeks:
                    built = review.build(week, history, *numbers)
                    done = review.write(week, built, paths.REVIEWS, client, model, now)
                    detail = "; ".join(done["problems"]) or f"attempt {done['attempts']}"
                    print(f"review: week of {week}: {done['status']} ({detail})")
    except (httpx.HTTPError, duckdb.Error, OSError, ValueError, LookupError) as error:
        # ValueError, LookupError: an answer that isn't what the model's server normally sends
        print(f"review: no new review ({type(error).__name__}); trying again next run")
    review.render(paths.REVIEWS, args.out)
    return 0


def run_prd(args: argparse.Namespace) -> int:
    """Draft an issue's requirements onto the approval desk, or write the document as it stands."""
    import httpx

    asked = prd.issue(args.issue)
    if args.render:
        prd.OUT.mkdir(parents=True, exist_ok=True)
        target = prd.OUT / f"{args.issue}.md"
        target.write_text(prd.render(args.issue, asked["title"], paths.DATA_DIR))
        print(f"prd: wrote {target}")
        return 0
    docs, now = paths.PROJECT_ROOT / "docs", datetime.now(UTC)
    with httpx.Client(base_url=args.endpoint, timeout=180) as client:
        done = prd.run(args.issue, asked, docs, paths.DATA_DIR, client, now)
    print(f"prd: drafted {', '.join(done['drafted']) or 'nothing new'}; decide with `grumble desk`")
    for section, problems in done["dropped"].items():
        print(f"prd: {section}: dropped {len(problems)} ({'; '.join(problems)})")
    for section in done["empty"]:
        print(f"prd: {section}: no usable draft; a person has to write it")
    return 0


def run_feedback(args: argparse.Namespace) -> int:
    """Put AI reviewers' and readers' feedback on the desk as draft issues, or open the approved
    ones on GitHub."""
    import httpx

    if args.create:
        for url in feedback.create(paths.DATA_DIR):
            print(f"feedback: opened {url}")
        return 0
    if args.fetch:
        print(f"feedback: {feedback.fetch(paths.DATA_DIR)} new answers from readers")
    if args.visit:
        kept = feedback.folder(paths.DATA_DIR) / "ai"
        kept.mkdir(parents=True, exist_ok=True)
        visited = json.loads(args.visit.read_text())["visited_at"]
        (kept / f"{visited[:19].replace(':', '')}.json").write_text(args.visit.read_text())
    with httpx.Client(base_url=args.endpoint, timeout=300) as client:
        done = feedback.run(paths.DATA_DIR, client, datetime.now(UTC))
    print(f"feedback: {done['messages']} new messages, {done['drafts']} drafts on the desk")
    for problem in done["dropped"]:
        print(f"feedback: dropped a draft ({problem})")
    return 0


def run_propose(args: argparse.Namespace) -> int:
    """Let the coding agent work on an issue, or open pull requests for the approved changes."""
    import httpx

    if args.push:
        for url in propose.push(paths.DATA_DIR, args.base):
            print(f"propose: opened {url}")
        return 0
    if args.issue is None:
        print("propose: give an issue's number, or --push")
        return 2
    asked = prd.issue(args.issue)  # only issues the repository's owner opened
    with httpx.Client(base_url=args.endpoint, timeout=300) as client:
        done = propose.run(args.issue, asked, args.base, paths.DATA_DIR, client, datetime.now(UTC))
    if done["summary"] and done["diff"]:
        print(f"propose: {done['files']} files, {done['lines']} lines; decide with `grumble desk`")
    else:
        print(f"propose: no change ({done['summary'] or 'ran out of steps'})")
    return 0


def run_ask(args: argparse.Namespace) -> int:
    """One question, or the evaluation questions with their score appended to results.jsonl."""
    import hashlib
    from datetime import UTC, datetime

    import httpx

    from grumble import metrics

    template = (ASK_EVALS / "prompts" / f"{args.prompt}.md").read_text()
    with (
        duckdb.connect(str(paths.WAREHOUSE), read_only=True) as con,
        httpx.Client(base_url=args.endpoint, timeout=120) as client,
    ):
        layer = metrics.SemanticLayer(paths.DBT_TARGET / "semantic_manifest.json", con)
        system = ask.prompt(template, con)
        try:
            model = client.get("/models").raise_for_status().json()["data"][0]["id"]
        except httpx.HTTPError as error:
            print(f"ask: no model answers at {args.endpoint} ({error})")
            return 1
        if args.score:
            summary, details = ask.score_all(
                layer, con, client, model, system, ask.load_questions(ASK_EVALS / "questions.json")
            )
            record = {
                "scored_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "prompt": args.prompt,
                "prompt_sha256": hashlib.sha256(template.encode()).hexdigest()[:12],
                "model": model,
                "form_checks": list(ask.FORM_CHECKS),
                **summary,
            }
            runs = ASK_EVALS / "runs" / args.prompt
            runs.mkdir(parents=True, exist_ok=True)
            (runs / "answers.json").write_text(json.dumps(details, indent=1) + "\n")
            with (ASK_EVALS / "results.jsonl").open("a") as f:
                f.write(json.dumps(record) + "\n")
            print(json.dumps(record, indent=2))
            return 0
        if not args.question:
            print("ask: give a question, or --score")
            return 2
        answer = ask.ask(layer, con, client, model, system, args.question)
    print(json.dumps(answer.query.model_dump(mode="json", exclude_defaults=True), indent=2))
    for note in answer.notes:
        print(f"note: {note}")
    for named, found in answer.companies.items():
        print(f"company {named!r} is {found!r}")
    if not answer.query.answerable:
        print(f"not answerable: {answer.query.reason}")
    elif answer.error:
        print(f"could not run it: {answer.error}")
    else:
        for row in answer.rows:
            print(row)
        print(answer.sql)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grumble", description=__doc__)
    sub = parser.add_subparsers(dest="step", required=True)
    pre = sub.add_parser("preflight", help="check there is room on disk before a run")
    pre.add_argument("--min-free-gb", type=float, default=15)
    fetch = sub.add_parser("fetch", help="download the bulk file if the CFPB published a new one")
    fetch.add_argument(
        "--every-days", type=int, default=0, help="skip unless the newest copy is this old"
    )
    backfill = sub.add_parser(
        "backfill", help="download past bulk files from the Internet Archive (closest capture)"
    )
    backfill.add_argument("days", nargs="*", type=date.fromisoformat, help="YYYY-MM-DD ...")
    backfill.add_argument("--list", action="store_true", help="list the captures and stop")
    bronze_cmd = sub.add_parser("bronze", help="land raw snapshots as bronze Parquet")
    bronze_cmd.add_argument(
        "--max-drop",
        type=float,
        default=bronze.MAX_DROP_SHARE,
        help="land a newest copy with up to this share fewer rows than the last (default 0.01)",
    )
    bronze_cmd.add_argument(
        "--all", action="store_true", help="every snapshot not yet in bronze (default: newest)"
    )
    sub.add_parser("lake", help="register bronze files in the Iceberg table and list its commits")
    sub.add_parser(
        "lineage", help="OpenLineage events from the last dbt build, to a file or OpenMetadata"
    )
    house = sub.add_parser(
        "lakehouse", help="start or stop local S3 storage and the Iceberg REST catalog (#66)"
    )
    house.add_argument("action", choices=("up", "down", "status"))
    stream_cmd = sub.add_parser(
        "stream", help="replay each copy's changes through Kafka and count them as a stream (#68)"
    )
    stream_cmd.add_argument(
        "action",
        choices=("up", "down", "status", "publish", "count", "check", "top", "reset"),
        help="up/down: the broker; publish: new copies to the topic; count: run the streaming "
        "job; check: its counts against the batch ones; top: the live counts; reset: forget them",
    )
    stream_cmd.add_argument("--follow", action="store_true", help="count: keep waiting for more")
    sub.add_parser("api", help="pull the last 30 days of complaints from the CFPB API (dlt)")
    enf = sub.add_parser(
        "enforcement", help="fetch the CFPB's enforcement actions (when due) and load them"
    )
    enf.add_argument(
        "--every-days", type=int, default=0, help="skip the fetch unless the last copy is this old"
    )
    enf.add_argument(
        "--reparse", action="store_true", help="parse the newest copy's saved pages again; no fetch"
    )
    fd = sub.add_parser("fdic", help="fetch every active bank's deposits (when due) and load them")
    fd.add_argument(
        "--every-days", type=int, default=0, help="skip the fetch unless the last copy is this old"
    )
    sub.add_parser("census", help="fetch a newer state population vintage, if any, and load it")
    sub.add_parser(
        "match", help="propose enforcement-to-complaint company matches for review (not scheduled)"
    )
    sub.add_parser("check", help="keep a same-day copy of the bulk file to check the API against")
    sub.add_parser("build", help="dbt build (all models and tests), then the dbt docs")
    late = sub.add_parser(
        "late-response", help="train and test the late-response model against its baseline"
    )
    late.add_argument("--out", type=Path, default=paths.MODELS / "late_response.json")
    late.add_argument(
        "--no-track",
        dest="track",
        action="store_false",
        help="don't log the run to the experiment log or register the model",
    )
    sub.add_parser(
        "link-companies",
        help="link complaint company names that are the same company (Splink); not scheduled",
    )
    sub.add_parser(
        "segments", help="group large companies by their complaint profile (k-means); not scheduled"
    )
    asking = sub.add_parser(
        "ask", help="answer a question through the semantic layer, with a local model (#64)"
    )
    asking.add_argument("question", nargs="?", help="the question, in plain English")
    asking.add_argument(
        "--score", action="store_true", help="ask the evaluation questions and record the score"
    )
    asking.add_argument("--prompt", default="v1", help="prompt version in evals/ask/prompts")
    asking.add_argument(
        "--endpoint",
        default=os.environ.get("GRUMBLE_ASK_ENDPOINT", ask.DEFAULT_ENDPOINT),
        help="OpenAI-compatible endpoint of the local model",
    )
    drafted = sub.add_parser(
        "incident",
        help="draft what went wrong in a failed run, with a local model and read-only tools (#77)",
    )
    drafted.add_argument("--run-id", required=True)
    drafted.add_argument(
        "--endpoint",
        default=os.environ.get("GRUMBLE_INCIDENT_ENDPOINT", incident.DEFAULT_ENDPOINT),
        help="OpenAI-compatible endpoint of the local model",
    )
    drafted.add_argument(
        "--airflow-logs",
        type=Path,
        default=Path(os.environ["AIRFLOW_HOME"]) / "logs"
        if os.environ.get("AIRFLOW_HOME")
        else None,
        help="Airflow's log folder, for each step's output (default: $AIRFLOW_HOME/logs)",
    )
    summarise = sub.add_parser(
        "summaries", help="write company page summaries with a local model, numbers checked (#78)"
    )
    summarise.add_argument(
        "--endpoint",
        default=os.environ.get("GRUMBLE_SUMMARY_ENDPOINT", summaries.DEFAULT_ENDPOINT),
        help="OpenAI-compatible endpoint of the local model",
    )
    made_up = sub.add_parser(
        "examples", help="draft made-up examples of common complaints onto the desk (#158)"
    )
    made_up.add_argument(
        "--endpoint",
        default=os.environ.get("GRUMBLE_SUMMARY_ENDPOINT", summaries.DEFAULT_ENDPOINT),
        help="OpenAI-compatible endpoint of the local model",
    )
    morning = sub.add_parser(
        "brief", help="list what needs attention after the daily run, for the maintainer (#130)"
    )
    morning.add_argument("--site", help="the live site, to check that the last deploy reached it")
    desk_page = sub.add_parser("desk", help="open the approval desk, on this machine only (#129)")
    desk_page.add_argument("--port", type=int, default=2719)
    desk_page.add_argument(
        "--host", default="127.0.0.1", help="another private address of this machine to open it on"
    )
    change = sub.add_parser(
        "propose", help="let a coding agent propose a change for an issue, never running it (#133)"
    )
    change.add_argument("issue", type=int, nargs="?", help="the GitHub issue's number")
    change.add_argument("--base", default="origin/main", help="the commit to start from")
    change.add_argument(
        "--push", action="store_true", help="open a draft pull request for each approved change"
    )
    change.add_argument(
        "--endpoint",
        default=os.environ.get("GRUMBLE_PROPOSE_ENDPOINT", propose.DEFAULT_ENDPOINT),
        help="OpenAI-compatible endpoint of the local model",
    )
    said = sub.add_parser(
        "feedback", help="group feedback into draft issues for a person to approve (#132)"
    )
    said.add_argument("--fetch", action="store_true", help="fetch readers' new answers first")
    said.add_argument("--visit", type=Path, help="add a visit by web/scripts/ai-review.ts first")
    said.add_argument(
        "--create", action="store_true", help="open the approved drafts as GitHub issues"
    )
    said.add_argument(
        "--endpoint",
        default=os.environ.get("GRUMBLE_FEEDBACK_ENDPOINT", feedback.DEFAULT_ENDPOINT),
        help="OpenAI-compatible endpoint of the local model",
    )
    requirements = sub.add_parser(
        "prd", help="draft an issue's requirements for a person to accept or rewrite (#131)"
    )
    requirements.add_argument("issue", type=int, help="the GitHub issue's number")
    requirements.add_argument(
        "--render", action="store_true", help="write docs/prds/<issue>.md from the desk"
    )
    requirements.add_argument(
        "--endpoint",
        default=os.environ.get("GRUMBLE_PRD_ENDPOINT", prd.DEFAULT_ENDPOINT),
        help="OpenAI-compatible endpoint of the local model",
    )
    weekly = sub.add_parser(
        "review", help="write the weekly review with a local model, every number checked (#128)"
    )
    weekly.add_argument(
        "--endpoint",
        default=os.environ.get("GRUMBLE_REVIEW_ENDPOINT", review.DEFAULT_ENDPOINT),
        help="OpenAI-compatible endpoint of the local model",
    )
    weekly.add_argument("--out", type=Path, default=paths.WEB_DATA)
    weekly.add_argument(
        "--correct",
        nargs=2,
        metavar=("MONDAY", "TEXT"),
        help="add a correction to the review of the week starting on MONDAY (YYYY-MM-DD)",
    )
    sub.add_parser(
        "themes", help="give each enforcement action a theme from a codebook; not scheduled"
    )
    sub.add_parser(
        "score",
        help="score the last 30 days of complaints for late-response risk and check for drift"
        " (trains a new model version first when one is due)",
    )
    rep = sub.add_parser("report", help="run the findings notebook and export it for the site")
    rep.add_argument("--out", type=Path, default=paths.WEB_DATA)
    pub = sub.add_parser("publish", help="write the small gold files the web app reads")
    pub.add_argument("--out", type=Path, default=paths.WEB_DATA)
    prom = sub.add_parser("promote", help="swap freshly published site data into place")
    prom.add_argument("staging", type=Path)
    status = sub.add_parser("status", help="close a run: write the status page's data")
    status.add_argument("--run-id", required=True)
    drv = sub.add_parser("drive", help="copy downloaded zips to the Google Drive cold archive")
    drv.add_argument("--keep", type=int, default=8, help="newest archived copies to keep")
    drill = sub.add_parser(
        "restore-drill",
        help="restore one archived zip from Drive, check it and rebuild bronze from it (scratch)",
    )
    drill.add_argument("snapshot", help="the snapshot date of an archived copy, YYYY-MM-DD")
    dev = sub.add_parser(
        "dev-copy", help="fill the dev data folder from production (never writes production)"
    )
    dev.add_argument(
        "--from",
        dest="prod",
        type=Path,
        default=Path(os.environ.get("GRUMBLE_PROD_DATA_DIR", paths.PROJECT_ROOT / "data")),
        help="the production data folder (default: GRUMBLE_PROD_DATA_DIR, else data/)",
    )
    dev.add_argument("--replace", action="store_true", help="start an existing dev folder over")
    prune = sub.add_parser("prune", help="delete downloaded zips already landed in bronze")
    prune.add_argument("--keep", type=int, default=2, help="newest zips to keep regardless")
    args = parser.parse_args(argv)
    folders = [paths.PROJECT_ROOT, paths.DATA_DIR, Path.home()]
    run_id = os.environ.get("GRUMBLE_RUN_ID")
    return ops.timed_step(paths.DATA_DIR, run_id, args.step, folders, lambda: run(args))


def run(args: argparse.Namespace) -> int:

    if args.step == "preflight":
        free = ops.preflight(paths.DATA_DIR, args.min_free_gb)
        print(f"preflight: {free:.1f} GB free on the data disk")
    elif args.step == "fetch":
        newest = bulk.latest_manifest(paths.RAW_BULK)
        last = newest.snapshot_date if newest else None
        if not ops.bulk_is_due(last, datetime.now(UTC).date(), args.every_days):
            print(f"bulk copy of {last} is recent enough; not fetching")
            return 0
        try:
            manifest = bulk.fetch(paths.RAW_BULK)
        except bulk.Unavailable as error:
            return bulk_missing("fetch", str(error))
        outage.clear(paths.DATA_DIR)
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
        # Never rewrite a loaded file: once it is in a lake commit, that version must not change.
        todo = [s for s in (snapshots if args.all else snapshots[-1:]) if s.name not in done]
        if not todo:
            print("bronze: every snapshot is already loaded")
        for snapshot in todo:
            result = bronze.load_snapshot(snapshot, paths.BRONZE, args.max_drop)
            print(f"bronze: {result.rows:,} rows -> {result.path}")
            if result.new_columns:
                print(f"note: columns beyond today's 15: {result.new_columns}", file=sys.stderr)
        print_registered(lake.register(paths.DATA_DIR))
    elif args.step == "lineage":
        from grumble import lineage

        events = lineage.dbt_events(
            paths.PROJECT_ROOT / "transform", paths.DBT_TARGET, paths.DATA_DIR
        )
        where = lineage.emit(events, paths.DATA_DIR)
        print(f"lineage: {json.dumps(lineage.summary(events))} -> {where}")
    elif args.step == "lakehouse":
        from grumble import lakehouse

        if args.action == "up":
            print(json.dumps(lakehouse.up(), indent=1))
            print("the lake uses it when GRUMBLE_CATALOG=rest")
        elif args.action == "down":
            lakehouse.down()
            print("lakehouse: stopped")
        else:
            print(json.dumps(lakehouse.status(), indent=1))
    elif args.step == "stream":
        from grumble import stream

        if args.action == "up":
            print(json.dumps(stream.up(), indent=1))
        elif args.action == "down":
            stream.down()
            print("stream: broker stopped")
        elif args.action == "status":
            print(json.dumps(stream.status(), indent=1))
        elif args.action == "publish":
            for sent in stream.publish(paths.WAREHOUSE):
                print(f"stream: published {sent['events']:,} events for {sent['copy']} "
                      f"in {sent['seconds']} s")  # fmt: skip
        elif args.action == "count":
            print(f"stream: {json.dumps(stream.count(follow=args.follow))}")
        elif args.action == "check":
            results = stream.check(paths.WAREHOUSE)
            for r in results:
                counts = f"{r['companies']:,} companies, {r['complaints']:,} complaints"
                print(f"stream: {r['copy']}: {counts}, {r['differences']} differences")
            if not results or any(r["differences"] for r in results):
                sys.exit(1)
        elif args.action == "top":
            for company, n in stream.top():
                print(f"{n:>10,}  {company}")
        else:
            stream.reset()
            print("stream: counts forgotten; the next count starts from the beginning")
    elif args.step == "lake":
        print_registered(lake.register(paths.DATA_DIR))
        info = lake.history(paths.DATA_DIR)
        if info is None:
            print("lake: no table yet; run `grumble bronze` first")
            return 0
        print(f"{info['table']} (Iceberg v{info['format_version']}, {info['columns']} columns,")
        print(f"  {info['schemas']} schema version(s), partitioned by {info['partitioned_by']})")
        for c in info["commits"]:
            print(
                f"  {c['committed_at']}  {c['snapshot_id']:>20}  release {c['release']}"
                f"  +{c['added_rows']:,} rows (total {c['total_rows']:,})"
            )
    elif args.step == "api":
        info = api.run(paths.WAREHOUSE, paths.DLT_STATE)
        print(info)
    elif args.step == "enforcement" and args.reparse:
        newest = enforcement.copies(paths.ENFORCEMENT)[-1]
        print(f"enforcement: parsed {enforcement.reparse(newest)} saved pages of {newest.name}")
        rows = enforcement.load(paths.ENFORCEMENT, paths.WAREHOUSE)
        print(f"enforcement: {rows} actions loaded into the warehouse")
    elif args.step == "enforcement":
        with enforcement.client() as http:
            got = enforcement.fetch(paths.ENFORCEMENT, http, every_days=args.every_days)
        if got is None:
            print("enforcement: the last copy is recent enough; not fetching")
        else:
            print(
                f"enforcement: {got.parsed} of {got.listed} actions parsed"
                + (f"; {len(got.missing)} unreadable (see missing.txt)" if got.missing else "")
            )
        rows = enforcement.load(paths.ENFORCEMENT, paths.WAREHOUSE)
        print(f"enforcement: {rows} actions loaded into the warehouse")
    elif args.step == "fdic":
        with fdic.client() as http:
            got = fdic.fetch(paths.FDIC, http, every_days=args.every_days)
        print(
            "fdic: the last copy is recent enough; not fetching"
            if got is None
            else f"fdic: saved {got.name}"
        )
        print(f"fdic: {fdic.load(paths.FDIC, paths.WAREHOUSE)} banks loaded into the warehouse")
    elif args.step == "census":
        with census.client() as http:
            got = census.fetch(paths.CENSUS, http)
        print("census: no newer vintage" if got is None else f"census: saved {got.name}")
        rows = census.load(paths.CENSUS, paths.WAREHOUSE)
        print(f"census: {rows} state-years loaded into the warehouse")
    elif args.step == "match":
        with duckdb.connect(str(paths.WAREHOUSE), read_only=True) as con:
            actions = dict(
                con.execute(
                    "select action_id, action_title from silver.stg_enforcement_actions"
                ).fetchall()
            )
            companies = [
                r[0] for r in con.execute("select company_name from gold.dim_company").fetchall()
            ]
        rows = match.update(match.read_rows(paths.MATCHES), match.propose(actions, companies))
        match.write_rows(paths.MATCHES, rows)
        todo = sum(r.decision == "" for r in rows)
        print(
            f"match: {sum(r.decision == 'accept' for r in rows)} accepted, "
            f"{sum(r.decision == 'reject' for r in rows)} rejected, {todo} to review"
            + (f" (fill in decision and note in {paths.MATCHES.name})" if todo else "")
        )
    elif args.step == "check":
        try:
            copy = check.refresh(paths.RAW_BULK, paths.BRONZE, paths.CHECK)
        except bulk.Unavailable as error:
            return bulk_missing("check", str(error))
        outage.clear(paths.DATA_DIR)
        print(f"check: copy of {copy.snapshot_date} ({copy.how})")
    elif args.step == "build":
        has_copy = check.current(paths.CHECK) is not None
        ops.dbt_build(
            paths.PROJECT_ROOT / "transform", paths.DBT_TARGET, paths.DATA_DIR, check_copy=has_copy
        )
        print("build: every dbt model and test passed; docs generated")
    elif args.step == "late-response":
        with duckdb.connect(str(paths.WAREHOUSE), read_only=True) as con:
            trained = late_response.train_and_test(con)
            data = tracking.data_version(con, paths.DATA_DIR)
        if trained is None:
            print("late-response: too few months with final outcomes to test a model")
            return 0
        result = trained.result
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2) + "\n")
        model, baseline = result["test"]["model"], result["test"]["baseline"]
        print(
            f"late-response: test {result['periods']['test']}: average precision "
            f"{model['average_precision']} (baseline {baseline['average_precision']}); "
            f"written to {args.out}"
        )
        if args.track:
            run_id = tracking.log_late_response(
                paths.MODELS, trained, data, late_response.settings()
            )
            print(f"late-response: logged run {run_id} and registered a new model version")
    elif args.step == "link-companies":
        with duckdb.connect(str(paths.WAREHOUSE), read_only=True) as con:
            linked = company_links.run(con, paths.LINK_LABELS, paths.LINKS)
        cv = linked["cross_validated"]
        print(
            f"link-companies: {linked['links']} links among {linked['names']:,} names"
            f" ({linked['pairs_compared']:,} pairs compared); cross-validated on the hand-checked"
            f" pairs: precision {cv['precision']}, recall {cv['recall']}; written to {paths.LINKS}"
        )
    elif args.step == "segments":
        with duckdb.connect(str(paths.WAREHOUSE), read_only=True) as con:
            grouped = segments.run(con, paths.SEGMENTS)
        chosen = next(row for row in grouped["choice"] if row["k"] == grouped["k"])
        print(
            f"segments: {grouped['companies']} companies in {grouped['k']} groups"
            f" (stability {chosen['stability_mean']}, silhouette {chosen['silhouette']});"
            f" written to {paths.SEGMENTS}"
        )
    elif args.step == "ask":
        return run_ask(args)
    elif args.step == "incident":
        return run_incident(args)
    elif args.step == "propose":
        return run_propose(args)
    elif args.step == "feedback":
        return run_feedback(args)
    elif args.step == "prd":
        return run_prd(args)
    elif args.step == "brief":
        now = datetime.now(UTC)
        made = brief.build(paths.DATA_DIR, paths.WEB_DATA, now, args.site)
        brief.save(paths.DATA_DIR, made)
        print(brief.text(paths.DATA_DIR, now))
    elif args.step == "desk":
        from grumble import desk_server

        return desk_server.run(paths.DATA_DIR, args.host, args.port)
    elif args.step == "review":
        return run_review(args)
    elif args.step == "summaries":
        import httpx

        from grumble import companies as company_pages

        with duckdb.connect(str(paths.WAREHOUSE), read_only=True) as con:
            _, pages = company_pages.build(con)
            before = company_pages.first_incomplete_month(con)
        try:
            with httpx.Client(base_url=args.endpoint, timeout=120) as client:
                counts = summaries.run(pages, before, paths.SUMMARIES, client)
        except httpx.HTTPError as error:
            # the model is optional: without it the pages keep the summaries they have
            print(f"summaries: skipped, no model answered ({type(error).__name__})")
            return 0
        print(f"summaries: {counts}; written to {paths.SUMMARIES}")
    elif args.step == "examples":
        import httpx

        with (
            duckdb.connect(str(paths.WAREHOUSE), read_only=True) as con,
            httpx.Client(base_url=args.endpoint, timeout=120) as client,
        ):
            made = patterns.draft_examples(con, paths.DATA_DIR, client, datetime.now(UTC))
        print(f"examples: {made}; decide with `grumble desk`")
    elif args.step == "themes":
        from fastembed import TextEmbedding

        from grumble.orders import search

        model = TextEmbedding(search.MODEL)
        copy = sorted(paths.ENFORCEMENT.glob("????-??-??"))[-1]
        found = themes.run(
            copy,
            paths.THEMES,
            lambda texts: [v.tolist() for v in model.passage_embed(texts)],
            lambda texts: [v.tolist() for v in model.query_embed(texts)],
            paths.THEME_CHECKS,
        )
        print(f"themes: {found['actions']} actions given one of {len(found['themes'])} themes")
        for tag in found["tag_checks"]:
            print(
                f"  tagged {tag['tag']}: {tag['first']} of {tag['actions']} in"
                f" {tag['theme']} ({tag['first_or_second']} as first or second theme)"
            )
        if read := found["reading_check"]:
            print(
                f"  read: first theme right for {read['first']} of {read['read']} held-out"
                f" actions, first or second for {read['first_or_second']}"
                + (f"; {read['stale']} checks are stale, read them again" if read["stale"] else "")
            )
        print(f"written to {paths.THEMES}")
    elif args.step == "score":
        with duckdb.connect(str(paths.WAREHOUSE), read_only=True) as con:
            scored = scoring.run(con, paths.MODELS, paths.DATA_DIR)
        if scored is None:
            print("score: no model, and too few months with final outcomes to train one")
            return 0
        out, retrained = scored
        version = out["model"]["version"]
        if retrained:
            print(f"score: trained and registered model version {version}")
        print(
            f"score: {out['complaints']:,} complaints from {out['scored_from']} to"
            f" {out['scored_to']} with model version {version}; mean risk {out['mean_risk']:.2%}"
        )
        for warning in out["warnings"]:
            print(f"score: WARNING {warning}")
    elif args.step == "report":
        page = report.export(args.out)
        print(f"published {page.name} for /findings/ ({page.stat().st_size:,} bytes)")
    elif args.step == "publish":
        written = publish.publish(
            paths.WAREHOUSE, paths.DBT_TARGET, paths.RAW_BULK, args.out, paths.MODELS
        )
        for path in written:
            print(f"published {path.relative_to(args.out)} ({path.stat().st_size:,} bytes)")
    elif args.step == "promote":
        ops.promote(args.staging, paths.WEB_DATA)
        print("promote: the new site data is in place")
    elif args.step == "status":
        status = ops.write_status(paths.DATA_DIR, paths.WEB_DATA, args.run_id, datetime.now(UTC))
        latest = status["runs"][0]
        print(
            f"status: run {latest['status']}"
            + (f" at {latest['failed_step']}" if latest["failed_step"] else "")
        )
        return 0 if latest["status"] == "succeeded" else 1
    elif args.step == "drive":
        folder = os.environ.get("GRUMBLE_DRIVE_FOLDER")
        if not folder:
            print("drive: set GRUMBLE_DRIVE_FOLDER to the archive folder's name", file=sys.stderr)
            return 2
        result = drive.sync(paths.RAW_BULK, drive.Drive(), folder, args.keep)
        print(
            f"drive: uploaded {len(result.uploaded)} ({', '.join(result.uploaded) or 'none'}), "
            f"{len(result.already)} already archived, removed {len(result.removed)} older"
        )
    elif args.step == "restore-drill":
        folder = os.environ.get("GRUMBLE_DRIVE_FOLDER")
        if not folder:
            print("restore-drill: set GRUMBLE_DRIVE_FOLDER to the archive folder", file=sys.stderr)
            return 2
        drilled = restore.drill(paths.DATA_DIR, drive.Drive(), folder, args.snapshot)
        steps = ", ".join(f"{k} {v:.0f}s" for k, v in drilled.seconds.items())
        print(
            f"restore-drill: {drilled.snapshot} restored ({drilled.bytes / 1e6:,.0f} MB), MD5 and"
            f" SHA-256 match, bronze rebuilt ({drilled.rows:,} rows) and identical to the lake's;"
            f" {steps}; total {sum(drilled.seconds.values()):.0f}s"
        )
    elif args.step == "dev-copy":
        print(f"dev-copy: {args.prod} -> {paths.DATA_DIR} ...", flush=True)
        copied = devcopy.copy_to_dev(args.prod, paths.DATA_DIR, replace=args.replace)
        print(
            f"dev-copy: warehouse copied, {copied.bronze_files} bronze files linked,"
            f" {copied.manifests} manifests, {copied.lake_commits} commits in dev's own lake"
        )
    elif args.step == "prune":
        removed = ops.prune_raw(paths.RAW_BULK, paths.BRONZE, args.keep)
        print(f"prune: removed {len(removed)} zip(s) already in bronze")
    return 0


def print_registered(added: list[lake.Registered]) -> None:
    for r in added:
        print(f"lake: committed release {r.release} ({r.rows:,} rows) to {lake.TABLE}")


if __name__ == "__main__":
    sys.exit(main())
