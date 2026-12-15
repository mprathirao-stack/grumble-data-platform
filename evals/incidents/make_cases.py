"""Make the incident evaluation's cases by injecting faults into the real pipeline (#77).

Each case runs in a throwaway data folder built from the test fixtures. The steps before the fault
are recorded as passing without running (they have nothing to do with it); the step that fails is
the real `grumble` command, run as its own process the way Airflow runs it, and its output is kept
as Airflow would keep it. Then `incident.collect` gathers what the draft's tools would show, and
the case is saved with the cause that was injected.

    uv run python evals/incidents/make_cases.py            # every case
    uv run python evals/incidents/make_cases.py empty_file # one

The real failed run of 15 Dec 2026 is collected separately (README.md).
"""

import csv
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "evals" / "incidents" / "cases"
BULK = "https://files.consumerfinance.gov/ccdb/complaints.csv.zip"
API = "https://www.consumerfinance.gov/data-research/consumer-complaints/search/api/v1/"
HEALTHY = {"bulk_file": f"HTTP 200 from {BULK}", "api": f"HTTP 200 from {API}"}
DISK = {"free_gb": 117.5, "data_folder_gb": 7.7}

# (name, injected cause, how, the step that fails)
# ruff: noqa: E501 (one fault per line reads best)
FAULTS = {
    "empty_file": ("short or empty file", "the new copy of the bulk file has its header and no rows", "bronze"),
    "missing_column": ("source changed shape", "the new copy has no 'Timely response?' column", "bronze"),
    "api_outage": ("source unavailable", "the CFPB API answers every request with HTTP 503", "api"),
    "duplicated_day": ("duplicate data", "one day's complaints appear twice in the copy", "build"),
    "cut_off_same_day": ("short or empty file", "the same-day copy is cut off after one complaint", "build"),
    "disk_full": ("out of disk", "the data folder's disk has 3 GB free, below the 15 GB minimum", "preflight"),
    "out_of_memory": ("out of memory", "dbt's DuckDB memory limit is far too small for the build", "build"),
    "code_error": ("code error", "a release with a bug in the publish step's company pages", "publish"),
    # the 2026-12-10 postmortem: the build killed by the operating system for using too much memory
    "killed_build": ("out of memory", "the build is killed from outside, as the OOM killer did", "build"),
}  # fmt: skip

# Made after the tools and prompt were changed on the cases above, and scored once: nothing was
# changed after seeing their results (README.md).
HELD_OUT = {
    "fetch_timeout": ("source unavailable", "every connection to the CFPB's file server times out", "fetch"),
    "api_renamed_field": ("source changed shape", "the API sends complaintId instead of complaint_id", "api"),
    "enforcement_no_space": ("out of disk", "the disk fills while the enforcement step saves pages", "enforcement"),
    "report_bug": ("code error", "a release with a bug in the findings report", "report"),
}  # fmt: skip
FAULTS |= HELD_OUT


def main() -> None:
    names = sys.argv[1:] or list(FAULTS)
    if len(names) > 1:  # each case in its own process: paths are fixed when grumble is imported
        for name in names:
            subprocess.run([sys.executable, __file__, name], check=True)
        return
    make(names[0])


def make(name: str) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="grumble-fault-"))
    data = tmp / "data"
    run_id = f"fault__{name}"
    os.environ["CFPB_DATA_DIR"] = str(data)

    from grumble import ops, sample

    def ok(*steps: str) -> None:
        for step in steps:
            ops.record_step(data, run_id, step, datetime.now(UTC), 0.1, None)

    def raw_copy(day: str, csv_text: str) -> None:
        raw = data / "raw" / "bulk" / day
        raw.mkdir(parents=True)
        with zipfile.ZipFile(raw / "complaints.csv.zip", "w") as zf:
            zf.writestr("complaints.csv", csv_text)
        manifest = {"snapshot_date": day, "sha256": "0" * 64, "last_modified": "x", "bytes": 1}
        (raw / "manifest.json").write_text(json.dumps(manifest))

    today = sample.TODAY.read_text()
    header, *rows = today.splitlines()
    before_build = ("preflight", "fetch", "bronze", "api", "check", "enforcement", "fdic", "census")
    prelude, env, sources, disk = "", {}, HEALTHY, DISK
    argv: list[str]
    kill_after: float | None = None

    if name in ("empty_file", "missing_column"):
        sample.land(data, sample.EARLIER, "2026-11-25")
        if name == "empty_file":
            raw_copy("2026-12-09", header + "\n")
        else:
            table = list(csv.reader(io.StringIO(today)))
            drop = table[0].index("Timely response?")
            out = io.StringIO()
            csv.writer(out, lineterminator="\n").writerows(
                [c for i, c in enumerate(r) if i != drop] for r in table
            )
            raw_copy("2026-12-09", out.getvalue())
        ok("preflight", "fetch")
        argv = ["bronze"]
    elif name == "api_outage":
        sample.land(data, sample.EARLIER, "2026-11-25")
        ok("preflight", "fetch", "bronze")
        prelude = (
            "import httpx\nfrom grumble.ingest import api\n"
            "api.http_client = lambda: httpx.Client(base_url=api.API_URL, transport="
            "httpx.MockTransport(lambda r: httpx.Response(503, text='Service Unavailable')))\n"
        )
        sources = {**HEALTHY, "api": f"HTTP 503 from {API}"}
        argv = ["api"]
    elif name == "duplicated_day":
        doubled = today + "\n".join(r for r in rows if r.startswith("2026-11-20")) + "\n"
        path = tmp / "doubled.csv"
        path.write_text(doubled)
        sample.land(data, path, "2026-12-09")  # the first copy: stored in full, as published
        ok(*before_build)
        argv = ["build"]
    elif name == "cut_off_same_day":
        sample.land(data, sample.TODAY, "2026-12-09")
        cut = tmp / "cut.csv"
        cut.write_text(header + "\n" + rows[0] + "\n")
        sample.land(tmp / "today", cut, "2026-12-10")
        same_day = data / "check" / "complaints" / "snapshot_date=2026-12-10" / "complaints.parquet"
        same_day.parent.mkdir(parents=True)
        shutil.copyfile(
            tmp / "today/bronze/complaints/snapshot_date=2026-12-10/complaints.parquet", same_day
        )
        ok(*before_build)
        argv = ["build"]
    elif name == "disk_full":
        prelude = (
            "import shutil, collections\nU = collections.namedtuple('usage', 'total used free')\n"
            "shutil.disk_usage = lambda p: U(1_000e9, 997e9, 3.0e9)\n"
        )
        disk = {"free_gb": 3.0, "data_folder_gb": 7.7}
        argv = ["preflight", "--min-free-gb", "15"]
    elif name in ("out_of_memory", "killed_build"):
        sample.land(data, sample.EARLIER, "2026-11-25")
        sample.land(data, sample.TODAY, "2026-12-09")
        ok(*before_build)
        if name == "out_of_memory":
            env = {"GRUMBLE_DUCKDB_MEMORY": "2MB"}
        else:
            kill_after = 6.0
        argv = ["build"]
    elif name == "code_error":
        sample.land(data, sample.TODAY, "2026-12-09")
        run([], ["build"], tmp, data, "", {})  # a good build first, outside the run
        ok(*before_build, "build")
        prelude = (
            "from grumble import companies\n"
            "def build(con):\n"
            "    total = None\n"
            "    for row in con.sql('select 1').fetchall():\n"
            "        total += row[0]\n"
            "companies.build = build\n"
        )
        argv = ["publish", "--out", str(tmp / "site")]
    elif name == "fetch_timeout":
        ok("preflight")
        prelude = (
            "import httpx\n"
            "def refuse(self, request):\n"
            "    raise httpx.ConnectTimeout('timed out', request=request)\n"
            "httpx.HTTPTransport.handle_request = refuse\n"
        )
        sources = {
            "bulk_file": f"no answer from {BULK}: ConnectTimeout",
            "api": f"HTTP 200 from {API}",
        }
        argv = ["fetch"]
    elif name == "api_renamed_field":
        sample.land(data, sample.EARLIER, "2026-11-25")
        ok("preflight", "fetch", "bronze")
        hits = sample.fixture_api_hits(sample.TODAY)
        for hit in hits:
            hit["_source"]["complaintId"] = hit["_source"].pop("complaint_id")
        (tmp / "hits.json").write_text(json.dumps(hits))
        prelude = (
            "import json, httpx\nfrom grumble.ingest import api\n"
            f"HITS = json.load(open({str(tmp / 'hits.json')!r}))\n"
            "page = {'hits': {'hits': HITS}, '_meta': {'last_updated': '2026-12-09T00:00:00',"
            " 'is_data_stale': False, 'has_data_issue': False}}\n"
            "api.http_client = lambda: httpx.Client(base_url=api.API_URL, transport="
            "httpx.MockTransport(lambda r: httpx.Response(200, json=page)))\n"
        )
        argv = ["api"]
    elif name == "enforcement_no_space":
        sample.land(data, sample.TODAY, "2026-12-09")
        ok("preflight", "fetch", "bronze", "api", "check")
        prelude = (
            "import errno, os\nfrom grumble.ingest import enforcement\n"
            "def fetch(folder, client, every_days=0):\n"
            "    raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC), str(folder / 'pages'))\n"
            "enforcement.fetch = fetch\n"
        )
        disk = {"free_gb": 0.0, "data_folder_gb": 7.9}
        argv = ["enforcement"]
    elif name == "report_bug":
        ok(*before_build, "build", "publish")
        prelude = (
            "from grumble import report\n"
            "def export(out):\n"
            "    page = None\n"
            "    return page.with_suffix('.html')\n"
            "report.export = export\n"
        )
        argv = ["report", "--out", str(tmp / "site")]
    else:
        raise SystemExit(f"no case {name!r}")

    output = run([("GRUMBLE_RUN_ID", run_id)], argv, tmp, data, prelude, env, kill_after)
    from grumble import incident

    bundle = incident.collect(
        data,
        run_id,
        None,
        tmp / "target" / "run_results.json",
        outputs={FAULTS[name][2]: output},
        sources=sources,
        disk=disk,
    )
    cause, how, step = FAULTS[name]
    assert bundle["failed_step"] == step, (name, bundle["failed_step"], output[-5:])
    CASES.mkdir(parents=True, exist_ok=True)
    group = "held-out" if name in HELD_OUT else "tuning"
    case = {"case": name, "set": group, "cause": cause, "how": how, "bundle": bundle}
    (CASES / f"{name}.json").write_text(json.dumps(case, indent=1) + "\n")
    print(f"{name}: failed at {step}; {output[-2] if len(output) > 1 else output[-1]}")
    shutil.rmtree(tmp)


def run(
    extra_env: list[tuple[str, str]],
    argv: list[str],
    tmp: Path,
    data: Path,
    prelude: str,
    env: dict[str, str],
    kill_after: float | None = None,
) -> list[str]:
    """Run one grumble step as its own process, as Airflow does; its output, as Airflow logs it."""
    code = (
        "import sys\nfrom pathlib import Path\nfrom grumble import paths\n"
        f"paths.DBT_TARGET = Path({str(tmp / 'target')!r})\n"
        + prelude
        + f"from grumble import cli\nsys.exit(cli.main({argv!r}))\n"
    )
    full_env = {**os.environ, "CFPB_DATA_DIR": str(data), **env, **dict(extra_env)}
    process = subprocess.Popen(
        [sys.executable, "-c", code],
        cwd=ROOT,
        env=full_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )
    if kill_after is not None:
        time.sleep(kill_after)
        os.killpg(process.pid, signal.SIGKILL)  # this process group only: the build we started
    out, _ = process.communicate()
    returned = 128 + 9 if process.returncode == -9 else process.returncode
    return [*out.splitlines(), f"Command exited with return code {returned}"]


if __name__ == "__main__":
    main()
