"""Reading the enforcement orders (#62): `uv run python -m grumble.orders <command>`.

sample           draw the evaluation sample and fetch its orders (evals/orders/sample.json)
check FILE...    validate records and say which quotes are not in the order
extract VERSION  read the sample's orders with the local model and prompt VERSION (runs/VERSION/)
verify VERSION   a second model checks every value of that run (runs/VERSION/verify.json)
score VERSION    score that run against the checked references; appended to results.jsonl
read VERSION     read every order once with prompt VERSION; a rerun reads only what is new
"""

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import httpx
from pydantic import ValidationError

from grumble import paths
from grumble.orders import (
    answer,
    documents,
    evidence,
    extract,
    library,
    score,
    search,
    verify,
)
from grumble.orders.schema import OrderRecord

EVALS = paths.PROJECT_ROOT / "evals" / "orders"
ORDERS = paths.PROJECT_ROOT / "data" / "raw" / "enforcement-orders"
SEARCH_DB = paths.PROJECT_ROOT / "data" / "enforcement-orders-search.duckdb"
SEARCH_EVALS = paths.PROJECT_ROOT / "evals" / "search"
ANSWER_EVALS = paths.PROJECT_ROOT / "evals" / "answers"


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


def sample_slugs() -> list[str]:
    return [o["slug"] for o in json.loads((EVALS / "sample.json").read_text())["orders"]]


def cmd_extract(version: str, endpoint: str) -> int:
    prompt = extract.load_prompt(EVALS, version)
    out = EVALS / "runs" / version
    out.mkdir(parents=True, exist_ok=True)
    (out / "prompt.md").write_text(prompt.text)  # the exact prompt, as the model saw it
    timings: dict[str, float] = {}
    failed: dict[str, str] = {}
    with httpx.Client(base_url=endpoint, timeout=900) as client:
        model = extract.model_name(client)
        for slug in sample_slugs():
            try:
                record, seconds = extract.extract(
                    client, model, prompt, documents.load_pages(ORDERS, slug)
                )
            except (httpx.HTTPError, ValueError) as error:
                failed[slug] = str(error)[:300]
                print(f"{slug}: failed ({error})")
                continue
            (out / f"{slug}.json").write_text(record.model_dump_json(indent=2) + "\n")
            timings[slug] = round(seconds, 1)
            print(f"{slug}: {seconds:.0f} s")
    run = {
        "prompt": version,
        "prompt_fingerprint": prompt.fingerprint,
        "model": model,
        "max_tokens": extract.MAX_TOKENS,
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "seconds": timings,
        "failed": failed,
    }
    (out / "run.json").write_text(json.dumps(run, indent=2) + "\n")
    return 1 if failed else 0


def cmd_fetch() -> int:
    """Download every order not stored yet (one request every 1.5 seconds)."""
    copy = newest_enforcement_copy()
    orders = [o for a in documents.read_actions(copy) if (o := documents.choose_order(a))]
    documents.fetch(orders, ORDERS)
    stored = [o for o in orders if (ORDERS / o.slug / "pages.json").exists()]
    readable = [o for o in stored if documents.is_readable(documents.load_pages(ORDERS, o.slug))]
    print(f"fetch: {len(orders)} orders, {len(stored)} stored, {len(readable)} readable")
    return 0


def embedder() -> tuple[search.Embed, search.Embed]:
    """The embedding model, for passages and for questions (bge adds an instruction to these)."""
    from fastembed import TextEmbedding

    model = TextEmbedding(search.MODEL)

    def embed_passages(texts: list[str]) -> list[list[float]]:
        return [v.tolist() for v in model.passage_embed(texts)]

    def embed_queries(texts: list[str]) -> list[list[float]]:
        return [v.tolist() for v in model.query_embed(texts)]

    return embed_passages, embed_queries


def readable_orders() -> list[dict]:
    copy = newest_enforcement_copy()
    orders = [o for a in documents.read_actions(copy) if (o := documents.choose_order(a))]
    return [
        {
            "slug": o.slug,
            "company": o.company,
            "filed_on": o.filed_on,
            "title": o.title,
            "url": o.url,
        }
        for o in orders
        if documents.is_readable(documents.load_pages(ORDERS, o.slug))
    ]


def cmd_index() -> int:
    """Split every readable order into passages, embed them, and write the search database."""
    started = time.monotonic()
    orders = readable_orders()
    embed_passages, _ = embedder()
    n = search.build(
        SEARCH_DB, orders, lambda slug: documents.load_pages(ORDERS, slug), embed_passages
    )
    print(f"index: {len(orders)} orders, {n} passages in {time.monotonic() - started:.0f} s")
    return 0


def run_searches(
    con: duckdb.DuckDBPyConnection, queries: list[str], embed_queries: search.Embed
) -> dict[str, list[list[search.Hit]]]:
    vectors = embed_queries(queries)
    out: dict[str, list[list[search.Hit]]] = {"keyword": [], "meaning": [], "combined": []}
    for q, v in zip(queries, vectors, strict=True):
        by_words, by_meaning = search.keyword(con, q), search.meaning(con, v)
        out["keyword"].append(by_words)
        out["meaning"].append(by_meaning)
        out["combined"].append(search.combined(by_words, by_meaning))
    return out


def cmd_search(query: str) -> int:
    _, embed_queries = embedder()
    with duckdb.connect(str(SEARCH_DB), read_only=True) as con:
        hits = run_searches(con, [query], embed_queries)["combined"][0][:5]
        for h in hits:
            slug, page, text = con.execute(
                "select slug, page, text from passages where id = ?", [h.passage_id]
            ).fetchone() or ("", 0, "")
            print(f"{slug} (page {page}): {text[:160]}...")
    return 0


def cmd_score_search() -> int:
    """Recall in the top 5 for keyword, meaning and combined search, appended to results.jsonl."""
    spec = json.loads((SEARCH_EVALS / "queries.json").read_text())["queries"]
    _, embed_queries = embedder()
    with duckdb.connect(str(SEARCH_DB), read_only=True) as con:
        orders = con.execute("select count(*) from orders").fetchone()
        passages = con.execute("select count(*) from passages").fetchone()
        results = run_searches(con, [q["query"] for q in spec], embed_queries)
    relevant = [set(q["relevant"]) for q in spec]
    styles = sorted({q["style"] for q in spec})
    line = {
        "scored_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "model": search.MODEL,
        "passage_words": search.PASSAGE_WORDS,
        "orders": orders[0] if orders else 0,
        "passages": passages[0] if passages else 0,
        "queries": len(spec),
        "recall_at_5": {m: search.recall_at(r, relevant) for m, r in results.items()},
        "recall_at_5_by_style": {
            style: {
                m: search.recall_at(
                    [r[i] for i, q in enumerate(spec) if q["style"] == style],
                    [relevant[i] for i, q in enumerate(spec) if q["style"] == style],
                )
                for m, r in results.items()
            }
            for style in styles
        },
        "top_5": {
            q["id"]: {m: [h.slug for h in r[i][:5]] for m, r in results.items()}
            for i, q in enumerate(spec)
        },
    }
    with (SEARCH_EVALS / "results.jsonl").open("a") as f:
        f.write(json.dumps(line) + "\n")
    print(
        json.dumps(
            {k: line[k] for k in ("orders", "passages", "recall_at_5", "recall_at_5_by_style")},
            indent=2,
        )
    )
    return 0


def answer_one(
    con: duckdb.DuckDBPyConnection,
    client: httpx.Client,
    model: str,
    system: str,
    question: str,
    embed_queries: search.Embed,
    passages: int = 8,
) -> answer.Answer:
    found = search.top_passages(con, question, embed_queries([question])[0], k=passages)
    return answer.ask(client, model, system, question, found)


def cmd_ask(question: str, version: str, endpoint: str) -> int:
    system = (ANSWER_EVALS / "prompts" / f"{version}.md").read_text()
    _, embed_queries = embedder()
    with (
        duckdb.connect(str(SEARCH_DB), read_only=True) as con,
        httpx.Client(base_url=endpoint, timeout=900) as client,
    ):
        a = answer_one(con, client, extract.model_name(client), system, question, embed_queries)
    print("Not in the orders." if a.reply.not_in_orders else a.reply.answer)
    for p in a.cited:
        print(f"  [{p.passage_id}] {p.slug}, page {p.page}: {p.text[:120]}...")
    return 0


def cmd_answer_eval(version: str, endpoint: str, passages: int) -> int:
    """Answer the 40 test questions; save every answer with its citations, score them, and append
    the scores to results.jsonl."""
    prompt_path = ANSWER_EVALS / "prompts" / f"{version}.md"
    system = prompt_path.read_text()
    spec = json.loads((ANSWER_EVALS / "questions.json").read_text())["questions"]
    _, embed_queries = embedder()
    urls: dict[str, str] = {}
    saved, marks = [], []
    with (
        duckdb.connect(str(SEARCH_DB), read_only=True) as con,
        httpx.Client(base_url=endpoint, timeout=900) as client,
    ):
        urls = dict(con.execute("select slug, url from orders").fetchall())
        model = extract.model_name(client)
        for q in spec:
            a = answer_one(con, client, model, system, q["question"], embed_queries, passages)
            m = answer.mark(a, q)
            marks.append((q, m))
            saved.append(
                {
                    "id": q["id"],
                    "question": q["question"],
                    "answer": a.reply.answer,
                    "not_in_orders": a.reply.not_in_orders,
                    "cited": [
                        {
                            "order": p.slug,
                            "page": p.page,
                            "url": f"{urls.get(p.slug, '')}#page={p.page}",
                        }
                        for p in a.cited
                    ],
                    "right": m.right,
                    "supported": m.supported,
                    "seconds": round(a.seconds, 1),
                }
            )
            print(f"{q['id']}: {'right' if m.right else 'wrong'} ({a.seconds:.0f} s)")
    out = ANSWER_EVALS / "runs" / f"{version}-top{passages}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "answers.json").write_text(json.dumps(saved, indent=2) + "\n")
    result = {
        "scored_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "prompt": version,
        "prompt_sha256": hashlib.sha256(system.encode()).hexdigest()[:12],
        "model": model,
        "passages": passages,
        "retrieval": f"top {passages} passages, keyword and {search.MODEL} fused",
        **answer.summary(marks),
    }
    with (ANSWER_EVALS / "results.jsonl").open("a") as f:
        f.write(json.dumps(result) + "\n")
    print(json.dumps(result, indent=2))
    return 0


def cmd_read(version: str, endpoint: str, limit: int | None) -> int:
    """Read every readable order once. Orders do not change, so a stored reading for the same
    document, prompt and model is reused, and a rerun only reads what is new."""
    copy = newest_enforcement_copy()
    orders = [o for a in documents.read_actions(copy) if (o := documents.choose_order(a))]
    documents.fetch(orders, ORDERS)  # only orders not stored yet are downloaded
    readable = [o for o in orders if documents.is_readable(documents.load_pages(ORDERS, o.slug))]
    prompt = extract.load_prompt(EVALS, version)
    counts = {"reused": 0, "read": 0, "failed": 0}
    with httpx.Client(base_url=endpoint, timeout=900) as client:
        model = extract.model_name(client)
        for o in readable:
            key = library.key_for(ORDERS, o.slug, prompt.fingerprint, model)
            if library.stored(ORDERS, o.slug, key) is not None:
                counts["reused"] += 1
                continue
            if limit is not None and counts["read"] >= limit:
                break
            try:
                record, seconds = extract.extract(
                    client, model, prompt, documents.load_pages(ORDERS, o.slug)
                )
            except (httpx.HTTPError, ValueError) as error:
                counts["failed"] += 1
                print(f"{o.slug}: failed ({str(error)[:200]})")
                continue
            library.store(ORDERS, o.slug, key, record, seconds)
            counts["read"] += 1
            print(f"{o.slug}: {seconds:.0f} s")
    print(
        f"read: {len(orders)} orders in the copy of {copy.name}, {len(readable)} readable; "
        f"{counts['read']} read now, {counts['reused']} already read, {counts['failed']} failed"
    )
    return 1 if counts["failed"] else 0


def cmd_verify(version: str, box_url: str | None) -> int:
    if not box_url:
        print("verify: set GRUMBLE_AI_BOX to the machine that serves the verifier")
        return 2
    run = EVALS / "runs" / version
    records = {
        f.stem: OrderRecord.model_validate_json(f.read_text())
        for f in sorted(run.glob("*.json"))
        if f.stem not in ("run", "verify")
    }
    pages = {slug: documents.load_pages(ORDERS, slug) for slug in records}
    guide = (EVALS / "field-guide.md").read_text()
    box = verify.Box(box_url)
    try:
        box.start()
        with httpx.Client(base_url=box.api, timeout=600) as client:
            results = verify.verify(client, guide, records, pages)
    except verify.BoxBusy as busy:
        print(f"verify: not started, the machine is in use ({busy}); try again later")
        return 3  # nothing was started, so nothing to stop
    except BaseException:
        box.stop()  # a failed or half-finished start still hands the machine back
        raise
    box.stop()  # hand the machine back, so the reading model returns
    out = {
        "verifier": verify.VERIFIER_MODEL,
        "field_guide_sha256": hashlib.sha256(guide.encode()).hexdigest()[:12],
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "orders": results,
    }
    (run / "verify.json").write_text(json.dumps(out, indent=2) + "\n")
    values = [v for vs in results.values() for v in vs]
    print(f"verify: {sum(v['verified'] for v in values)} of {len(values)} values verified")
    return 0


def cmd_score(version: str) -> int:
    run = json.loads((EVALS / "runs" / version / "run.json").read_text())
    total = score.Score()
    missing = []
    verify_file = EVALS / "runs" / version / "verify.json"
    verdicts = json.loads(verify_file.read_text())["orders"] if verify_file.exists() else None
    checked: list[tuple[bool, bool]] = []
    for slug in sample_slugs():
        reference = EVALS / "reference" / f"{slug}.json"
        got = EVALS / "runs" / version / f"{slug}.json"
        if not reference.exists():
            continue  # only checked references count
        if not got.exists():
            missing.append(slug)
            got_record = OrderRecord(
                laws=[], conduct=[], changes=[], civil_penalty_usd=None,
                redress_usd=None, disgorgement_usd=None, term_years=None,
            )  # fmt: skip
        else:
            got_record = OrderRecord.model_validate_json(got.read_text())
        reference_record = OrderRecord.model_validate_json(reference.read_text())
        score.add(total, got_record, reference_record, documents.load_pages(ORDERS, slug))
        if verdicts is not None:
            for v in verdicts.get(slug, []):
                checked.append(
                    (v["verified"], score.is_right(reference_record, v["field"], v["value"]))
                )
    result = {
        "prompt": version,
        "prompt_fingerprint": run["prompt_fingerprint"],
        "model": run["model"],
        "run_finished_at": run["finished_at"],
        "scored_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "no_answer": missing,
        **total.summary(),
        "verification": score.verification(checked) if verdicts is not None else None,
    }
    with (EVALS / "results.jsonl").open("a") as f:
        f.write(json.dumps(result) + "\n")
    print(json.dumps(result, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m grumble.orders")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("sample", help="draw the evaluation sample and fetch its orders")
    check = sub.add_parser("check", help="validate records and check their quotes")
    check.add_argument("files", nargs="+", type=Path)
    ext = sub.add_parser("extract", help="read the sample's orders with the local model")
    ext.add_argument("version", help="a prompt in evals/orders/prompts/, such as v1")
    ext.add_argument(
        "--endpoint",
        default=os.environ.get("GRUMBLE_LLM_ENDPOINT", extract.DEFAULT_ENDPOINT),
        help="an OpenAI-compatible endpoint (default: GRUMBLE_LLM_ENDPOINT, else a local vLLM)",
    )
    sub.add_parser("fetch", help="download every order not stored yet")
    sub.add_parser("index", help="build the search database over every readable order")
    srch = sub.add_parser("search", help="search the orders by words and meaning")
    srch.add_argument("query")
    sub.add_parser("score-search", help="score the 30 test searches; appended to results.jsonl")
    endpoint = os.environ.get("GRUMBLE_LLM_ENDPOINT", extract.DEFAULT_ENDPOINT)
    ask_p = sub.add_parser("ask", help="answer a question from the orders, citing passages")
    ask_p.add_argument("question")
    ask_p.add_argument("--prompt", default="v1")
    ask_p.add_argument("--endpoint", default=endpoint)
    ev = sub.add_parser("answer-eval", help="answer and score the 40 test questions")
    ev.add_argument("version", help="a prompt in evals/answers/prompts/")
    ev.add_argument("--endpoint", default=endpoint)
    ev.add_argument("--passages", type=int, default=8, help="passages given to the model")
    rd = sub.add_parser("read", help="read every order once; a rerun reads only what is new")
    rd.add_argument("version", help="a prompt in evals/orders/prompts/")
    rd.add_argument("--limit", type=int, help="read at most this many new orders")
    rd.add_argument(
        "--endpoint", default=os.environ.get("GRUMBLE_LLM_ENDPOINT", extract.DEFAULT_ENDPOINT)
    )
    ver = sub.add_parser("verify", help="a second model checks every value of a run")
    ver.add_argument("version")
    sc = sub.add_parser("score", help="score a run against the checked references")
    sc.add_argument("version")
    args = parser.parse_args(argv)
    if args.command == "sample":
        return cmd_sample()
    if args.command == "extract":
        return cmd_extract(args.version, args.endpoint)
    if args.command == "fetch":
        return cmd_fetch()
    if args.command == "index":
        return cmd_index()
    if args.command == "search":
        return cmd_search(args.query)
    if args.command == "score-search":
        return cmd_score_search()
    if args.command == "ask":
        return cmd_ask(args.question, args.prompt, args.endpoint)
    if args.command == "answer-eval":
        return cmd_answer_eval(args.version, args.endpoint, args.passages)
    if args.command == "read":
        return cmd_read(args.version, args.endpoint, args.limit)
    if args.command == "verify":
        return cmd_verify(args.version, os.environ.get("GRUMBLE_AI_BOX"))
    if args.command == "score":
        return cmd_score(args.version)
    return cmd_check(args.files)


if __name__ == "__main__":
    sys.exit(main())
