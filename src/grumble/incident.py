"""A first draft of what went wrong when the daily run fails (#77).

When a run fails, someone has to work out why. This drafts the answer for them: a local open model
investigates with read-only tools and writes a likely cause, each claim pointing to the evidence it
came from. It cannot rerun, change or deploy anything: its tools only read.

How it works:
1. `collect` gathers everything the tools can show about one run into a bundle: every step attempt
   in the run's log, each step's command output (from Airflow's logs), the dbt tests that failed,
   the stored copies of the bulk file, the runs before it, whether the CFPB's file and API answer
   now, and the free disk. Local paths are taken out, since the draft is published.
2. `draft` gives the model the bundle as tools (`run_steps`, `step_output`, ...). Each line a tool
   returns has an id ("out:check:12"). The model calls tools until it has seen enough (at most
   MAX_TOOL_CALLS), then fills in a form: a cause from a fixed list, a sentence on it, and claims,
   each with the ids of the lines that support it.
3. `checked` keeps only what the evidence supports: an id the model never saw is dropped, a number
   that is not in the lines it cites drops the claim, and a cause with no valid evidence becomes
   "unknown".

The draft goes on the status page next to the failed run, labelled as an unconfirmed draft by an AI
model. It is scored on faults injected on purpose (evals/incidents/).
"""

from __future__ import annotations

import json
import re
import shutil
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, get_args

import httpx

from grumble import ops

DEFAULT_ENDPOINT = "http://127.0.0.1:8009/v1"
MAX_TOOL_CALLS = 8
OUTPUT_LINES = 60  # the end of a step's output: where the error is
PREVIOUS_RUNS = 7

Cause = Literal[
    "source unavailable",
    "source changed shape",
    "short or empty file",
    "duplicate data",
    "data test failed",
    "out of disk",
    "out of memory",
    "credentials",
    "code error",
    "unknown",
]
CAUSES: tuple[str, ...] = get_args(Cause)

# ---------------------------------------------------------------------------------------------
# 1. What the tools can see


def public(text: str) -> str:
    """Local paths out: the draft and its evidence are published."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)  # terminal colours (dbt)
    text = re.sub(r"(?:/[^\s'\"():]+)*/(src/grumble/|site-packages/|transform/)", r"…/\1", text)
    text = re.sub(r"/(?:home|Users|root)\b[^\s'\"]*", "~", text)  # the rest of a user's folder
    text = re.sub(r"/tmp/[^\s'\"]*", "…", text)
    return text


def step_output(airflow_logs: Path, run_id: str, step: str) -> list[str]:
    """The command output of a step's last attempt, from Airflow's task log (one JSON event per
    line; the command's own lines come from the subprocess hook). Empty if there is no log."""
    folder = airflow_logs / "dag_id=grumble_daily" / f"run_id={run_id}" / f"task_id={step}"
    attempts = sorted(folder.glob("attempt=*.log"), key=lambda p: int(p.stem.split("=")[1]))
    if not attempts:
        return []
    lines: list[str] = []
    for raw in attempts[-1].read_text(errors="replace").splitlines():
        try:
            event = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if str(event.get("logger", "")).endswith("SubprocessHook"):
            lines.append(public(str(event.get("event", ""))))
    if "Output:" in lines:
        lines = lines[lines.index("Output:") + 1 :]
    return lines[-OUTPUT_LINES:]


def dbt_failures(run_results: Path) -> tuple[str | None, list[dict[str, str]]]:
    """When the last dbt build finished, and the nodes that errored or whose test failed in it."""
    if not run_results.exists():
        return None, []
    found = json.loads(run_results.read_text())
    return (
        found.get("metadata", {}).get("generated_at"),
        [
            {
                "node": r["unique_id"].split(".")[
                    2
                ],  # model.grumble.<name> or test.grumble.<name>.<hash>
                "status": r["status"],
                "message": public(str(r.get("message") or ""))[:300],
            }
            for r in found.get("results", [])
            if r.get("status") in ("error", "fail")
        ],
    )


def stored_copies(data_dir: Path) -> list[dict[str, Any]]:
    """The copies in the lake, then the same-day check copy (if any) that the build compares the
    lake with."""
    from grumble.ingest import bronze

    found = [
        {
            "copy": c.date,
            "kind": "lake, stored as changes" if c.changes else "lake, stored in full",
            "complaints": bronze.copy_rows(c.path),
            "bytes": c.path.stat().st_size,
        }
        for c in bronze.copies(data_dir / "bronze")
    ]
    for path in sorted(
        (data_dir / "check" / "complaints").glob("snapshot_date=*/complaints.parquet")
    ):
        found.append(
            {
                "copy": path.parent.name.split("=")[1],
                "kind": "same-day check copy",
                "complaints": bronze.copy_rows(path),
                "bytes": path.stat().st_size,
            }
        )
    return found


def source_status(client: httpx.Client, bulk_url: str, api_url: str) -> dict[str, str]:
    """Whether the CFPB's bulk file and search API answer now."""
    found = {}
    for name, url, method in (("bulk_file", bulk_url, "HEAD"), ("api", api_url, "GET")):
        try:
            response = client.request(method, url, params={"size": 1} if name == "api" else None)
            found[name] = f"HTTP {response.status_code} from {url}"
        except httpx.HTTPError as error:
            found[name] = f"no answer from {url}: {type(error).__name__}"
    return found


def collect(
    data_dir: Path,
    run_id: str,
    airflow_logs: Path | None,
    run_results: Path,
    client: httpx.Client | None = None,
    outputs: dict[str, list[str]] | None = None,
    sources: dict[str, str] | None = None,
    disk: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Everything the tools show about one run, with local paths taken out. outputs, sources and
    disk replace what would be read: the evaluation's injected faults bring their own."""
    from grumble.ingest import api, bulk

    lines = ops.read_run(data_dir, run_id)
    steps = list(dict.fromkeys(line["step"] for line in lines))
    history_file = ops.runs_dir(data_dir) / "history.jsonl"
    history = (
        [json.loads(x) for x in history_file.read_text().splitlines()]
        if history_file.exists()
        else []
    )
    before = [r for r in history if r["run_id"] != run_id][-PREVIOUS_RUNS:]
    if sources is None:
        own = client is None
        client = client or httpx.Client(
            headers={"User-Agent": bulk.USER_AGENT}, follow_redirects=True, timeout=30
        )
        try:
            sources = source_status(client, bulk.BULK_URL, api.API_URL)
        finally:
            if own:
                client.close()
    usage = shutil.disk_usage(data_dir)
    summary = ops.summarize(data_dir, run_id, datetime.now(UTC))
    built_at, failures = dbt_failures(run_results)
    return {
        "run_id": run_id,
        "failed_step": summary["failed_step"],
        "run_lines": [{**x, "error": public(x["error"]) if x["error"] else None} for x in lines],
        "step_output": {k: [public(x) for x in v][-OUTPUT_LINES:] for k, v in outputs.items()}
        if outputs is not None
        else {s: step_output(airflow_logs, run_id, s) for s in steps if airflow_logs is not None},
        "dbt_built_at": built_at,
        "dbt_failures": failures,
        "copies": stored_copies(data_dir),
        "previous_runs": [
            {k: r[k] for k in ("run_id", "finished_at", "status", "failed_step")} for r in before
        ],
        "sources": sources,
        "disk": disk
        or {
            "free_gb": round(usage.free / 1e9, 1),
            "data_folder_gb": round((lines[-1].get("data_bytes") or 0) / 1e9, 1) if lines else None,
        },
    }


# ---------------------------------------------------------------------------------------------
# 2. The tools, over a bundle: each returns lines with ids the draft must cite


def tool_lines(bundle: dict[str, Any], name: str, args: dict[str, Any]) -> list[tuple[str, str]]:
    if name == "run_steps":
        failed = bundle["failed_step"]
        unrecorded = (
            [
                (
                    "run:unrecorded",
                    f"no result was recorded for step {failed}, the step the run failed at: its"
                    " process ended without recording one (stopped or killed), or never started",
                )
            ]
            if failed and failed not in {x["step"] for x in bundle["run_lines"]}
            else []
        )
        return unrecorded + [
            (
                f"run:{i}",
                f"{x['started_at']} step {x['step']} "
                + (
                    f"ok in {x['seconds']}s"
                    if x["ok"]
                    else f"failed after {x['seconds']}s: {x['error']}"
                ),
            )
            for i, x in enumerate(bundle["run_lines"], 1)
        ]
    if name == "step_output":
        step = str(args.get("step", ""))
        out = bundle["step_output"].get(step)
        if out is None:
            return [(f"out:{step}:none", f"no output recorded for step {step!r}")]
        return [(f"out:{step}:{i}", line) for i, line in enumerate(out, 1)]
    if name == "dbt_failures":
        built = ("dbt:built", f"the last dbt build finished at {bundle['dbt_built_at']}")
        found = bundle["dbt_failures"]
        if not found:
            return [built, ("dbt:none", "no dbt node failed in that build")]
        return [built] + [
            (f"dbt:{i}", f"{f['node']} {f['status']}: {f['message']}")
            for i, f in enumerate(found, 1)
        ]
    if name == "stored_copies":
        return [
            (
                f"copy:{c['copy']}" + (":check" if c["kind"].startswith("same-day") else ""),
                f"copy of {c['copy']} ({c['kind']}): {c['complaints']:,} complaints,"
                f" {c['bytes']:,} bytes",
            )
            for c in bundle["copies"]
        ] or [("copy:none", "no copies stored")]
    if name == "previous_runs":
        return [
            (
                f"prev:{i}",
                f"run {r['run_id']} finished {r['finished_at']}: {r['status']}"
                + (f" at {r['failed_step']}" if r["failed_step"] else ""),
            )
            for i, r in enumerate(bundle["previous_runs"], 1)
        ] or [("prev:none", "no earlier runs recorded")]
    if name == "source_status":
        return [(f"src:{k}", v) for k, v in bundle["sources"].items()]
    if name == "disk_space":
        d = bundle["disk"]
        return [
            ("disk:free", f"{d['free_gb']} GB free"),
            ("disk:data", f"data folder {d['data_folder_gb']} GB"),
        ]
    return [(f"error:{name}", f"there is no tool called {name}")]


TOOLS = [
    (
        "run_steps",
        "Every step attempt of the failed run, in order: when, how long, and its error.",
        {},
    ),
    (
        "step_output",
        "The last lines of one step's command output, where tracebacks and error messages are.",
        {"step": {"type": "string", "description": "a step name from run_steps, e.g. check"}},
    ),
    ("dbt_failures", "The dbt models and data tests that errored or failed in the last build.", {}),
    (
        "stored_copies",
        "The copies of the CFPB bulk file stored in the lake, with complaint counts.",
        {},
    ),
    ("previous_runs", "The runs before this one and whether they succeeded.", {}),
    ("source_status", "Whether the CFPB's bulk file and search API answer right now.", {}),
    ("disk_space", "Free disk space and the size of the data folder.", {}),
]


def tool_specs() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": text,
                "parameters": {"type": "object", "properties": props, "required": list(props)},
            },
        }
        for name, text, props in TOOLS
    ]


# ---------------------------------------------------------------------------------------------
# 3. The draft

SYSTEM = """You investigate why a scheduled data pipeline run failed and draft an incident note \
for a person to confirm. The pipeline downloads the US CFPB complaint database (a bulk file and an \
API), stores copies in a lake, builds a warehouse with dbt and publishes a website.

You can only read, through the tools; you cannot rerun, fix or deploy anything. Look at the failed \
step's output first, then check whatever could confirm or rule out a cause (sources, copies, dbt \
tests, disk, earlier runs). Every line a tool returns starts with an id in square brackets."""

FORM = """Now write the draft. Rules:
- cause: the one most likely cause from the list:
  - source unavailable: a CFPB file or API could not be downloaded (an HTTP error, a timeout).
  - source changed shape: it downloaded, but its columns or format are not what is expected.
  - short or empty file: a downloaded copy has far fewer rows than it should.
  - duplicate data: the same complaints appear more than once.
  - data test failed: a dbt data test failed and nothing shows a deeper cause.
  - out of disk: the disk ran short (the preflight disk check, "No space left on device").
  - out of memory: memory ran short (an out-of-memory error, a process killed from outside with \
exit code 137).
  - credentials: a login or permission was refused.
  - code error: a bug in the pipeline's own code.
  - unknown: the evidence does not show a cause.
  A failed data test is a symptom: if the evidence shows why it failed, name that cause.
- cause_text: one sentence on what probably happened.
- cause_evidence and each claim's evidence: ids of the lines that support it, copied exactly.
- claims: up to 5 short facts from the evidence. Copy any number exactly as it appears in a line.
- checks: up to 3 things a person should check next. Suggestions only: say nothing was fixed."""


def form_schema() -> dict[str, Any]:
    ids = {"type": "array", "items": {"type": "string"}}
    return {
        "type": "object",
        "properties": {
            "cause": {"type": "string", "enum": list(CAUSES)},
            "cause_text": {"type": "string"},
            "cause_evidence": ids,
            "claims": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"text": {"type": "string"}, "evidence": ids},
                    "required": ["text", "evidence"],
                },
            },
            "checks": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["cause", "cause_text", "cause_evidence", "claims", "checks"],
    }


@dataclass
class Draft:
    cause: str
    cause_text: str | None
    cause_evidence: list[dict[str, str]]
    claims: list[dict[str, Any]]
    checks: list[str]
    dropped_claims: int
    tool_calls: list[str]
    model: str
    seconds: float

    def as_json(self) -> dict[str, Any]:
        return {
            "cause": self.cause,
            "cause_text": self.cause_text,
            "cause_evidence": self.cause_evidence,
            "claims": self.claims,
            "checks": self.checks,
            "dropped_claims": self.dropped_claims,
            "tool_calls": self.tool_calls,
            "model": self.model,
            "drafted_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }


DIGITS = re.compile(r"\d[\d,.]*\d|\d")


def numbers_supported(text: str, evidence: list[str]) -> bool:
    """Every number in the text appears in the evidence it cites (commas ignored)."""
    seen = " ".join(evidence).replace(",", "")
    return all(n.replace(",", "").rstrip(".") in seen for n in DIGITS.findall(text))


def checked(form: dict[str, Any], seen: dict[str, str]) -> tuple[dict[str, Any], int]:
    """Keep only claims whose evidence the model was shown and whose numbers that evidence holds.
    Returns the checked form and how many claims were dropped."""

    def lines(ids: list[str]) -> list[dict[str, str]]:
        # a citation may be the bare id or the whole line as shown, "[id] text"
        bare = [re.sub(r"^\[?([^\]\s]+)\]?.*$", r"\1", str(i).strip()) for i in ids]
        return [{"id": i, "text": seen[i]} for i in dict.fromkeys(bare) if i in seen]

    claims, dropped = [], 0
    for claim in form["claims"][:5]:
        support = lines(claim["evidence"])
        if support and numbers_supported(claim["text"], [s["text"] for s in support]):
            claims.append({"text": claim["text"], "evidence": support})
        else:
            dropped += 1
    # the cause stands on its evidence; its sentence only if the numbers in it are in that evidence
    cause_support = lines(form["cause_evidence"])
    text_ok = numbers_supported(form["cause_text"], [s["text"] for s in cause_support])
    return {
        "cause": form["cause"] if cause_support else "unknown",
        "cause_text": form["cause_text"] if cause_support and text_ok else None,
        "cause_evidence": cause_support,
        "claims": claims,
        "checks": [str(c) for c in form["checks"][:3]],
    }, dropped


def draft(bundle: dict[str, Any], client: httpx.Client) -> Draft:
    """Investigate the run in the bundle with the tools, then fill in the form."""
    started = time.monotonic()
    model = client.get("/models").raise_for_status().json()["data"][0]["id"]
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM},
        {
            "role": "user",
            "content": f"Run {bundle['run_id']} failed at {bundle['failed_step']}. Investigate.",
        },
    ]
    seen: dict[str, str] = {}
    calls: list[str] = []
    while len(calls) < MAX_TOOL_CALLS:
        reply = post(client, model, messages, tools=tool_specs())
        message = reply["choices"][0]["message"]
        wanted = message.get("tool_calls") or []
        if not wanted:
            break
        messages.append(
            {"role": "assistant", "content": message.get("content") or "", "tool_calls": wanted}
        )
        for call in wanted[: MAX_TOOL_CALLS - len(calls)]:
            name = call["function"]["name"]
            try:
                args = json.loads(call["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            found = tool_lines(bundle, name, args if isinstance(args, dict) else {})
            seen.update(found)
            calls.append(
                name + (f"({args['step']})" if isinstance(args, dict) and "step" in args else "")
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": "\n".join(f"[{i}] {text}" for i, text in found),
                }
            )
    messages.append({"role": "user", "content": FORM})
    reply = post(
        client,
        model,
        messages,
        response_format={
            "type": "json_schema",
            "json_schema": {"name": "incident", "schema": form_schema()},
        },
    )
    form = json.loads(reply["choices"][0]["message"]["content"])
    kept, dropped = checked(form, seen)
    return Draft(
        **kept,
        dropped_claims=dropped,
        tool_calls=calls,
        model=model,
        seconds=round(time.monotonic() - started, 1),
    )


def post(client: httpx.Client, model: str, messages: list[dict[str, Any]], **extra: Any) -> dict:
    return (
        client.post(
            "/chat/completions",
            json={
                "model": model,
                "temperature": 0,
                "max_tokens": 1500,
                "messages": messages,
                "chat_template_kwargs": {"enable_thinking": False},
                **extra,
            },
        )
        .raise_for_status()
        .json()
    )
