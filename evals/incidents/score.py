"""Score the incident drafts on the cases in cases/ (#77).

For each case the local model drafts from the case's evidence alone, exactly as `grumble incident`
does on a real run, and the draft is compared with the cause that was injected. Results go to
results.json (one line a case, and the totals), which docs/incidents.md quotes.

    uv run python evals/incidents/score.py
"""

import json
import os
import sys
from pathlib import Path
from typing import Any

import httpx

from grumble import incident

HERE = Path(__file__).parent


def main() -> int:
    endpoint = os.environ.get("GRUMBLE_INCIDENT_ENDPOINT", incident.DEFAULT_ENDPOINT)
    rows: list[dict[str, Any]] = []
    with httpx.Client(base_url=endpoint, timeout=180) as client:
        for path in sorted((HERE / "cases").glob("*.json")):
            case = json.loads(path.read_text())
            drafted = incident.draft(case["bundle"], client)
            rows.append(
                {
                    "case": case["case"],
                    "set": case["set"],
                    "injected": case["cause"],
                    "drafted": drafted.cause,
                    "right": drafted.cause == case["cause"],
                    "cause_text": drafted.cause_text,
                    "claims_kept": len(drafted.claims),
                    "claims_dropped": drafted.dropped_claims,
                    "tool_calls": drafted.tool_calls,
                    "seconds": drafted.seconds,
                    "model": drafted.model,
                }
            )
            mark = "right" if rows[-1]["right"] else "WRONG"
            print(
                f"{mark:5}  {case['set']:8} {case['case']:24} {case['cause']:22} → {drafted.cause}"
            )
    totals = {}
    for group in ("tuning", "held-out"):
        own = [r for r in rows if r["set"] == group]
        totals[group] = {
            "cases": len(own),
            "right_cause": sum(r["right"] for r in own),
            "claims": sum(r["claims_kept"] + r["claims_dropped"] for r in own),
            "claims_kept": sum(r["claims_kept"] for r in own),
        }
        t = totals[group]
        print(
            f"{group}: {t['right_cause']} of {t['cases']} causes right;"
            f" {t['claims_kept']} of {t['claims']} claims kept"
        )
    results = {"model": rows[0]["model"] if rows else None, "totals": totals, "cases": rows}
    (HERE / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
