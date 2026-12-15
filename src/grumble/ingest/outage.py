"""When the CFPB's bulk file is missing, the run goes on without it, for a while (D42).

The bulk file is fetched for two things: a new copy for the lake (`fetch`, when one is due) and the
same-day check copy (`check`). If the CFPB stops serving it, both steps record the outage here and
let the run continue: the lake keeps its newest copy, the check copy stays the last one downloaded,
and the API still brings in each day's new complaints. The status page says since when the file
has been missing. After GRACE_DAYS the steps fail again, so the data can't go stale unnoticed.

The record (`runs/bulk_outage.json`) is removed the first time the file answers again.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

GRACE_DAYS = 7


def grace_days() -> int:
    return int(os.environ.get("GRUMBLE_BULK_GRACE_DAYS", GRACE_DAYS))


def record_file(data_dir: Path) -> Path:
    return data_dir / "runs" / "bulk_outage.json"


def current(data_dir: Path) -> dict[str, Any] | None:
    """The open outage, if the bulk file is missing: since, last_checked, error, grace_days."""
    path = record_file(data_dir)
    return json.loads(path.read_text()) if path.exists() else None


class TooLong(RuntimeError):
    """The bulk file has been missing for longer than the grace period."""


def note(data_dir: Path, error: str, at: datetime | None = None) -> dict[str, Any]:
    """Record that the bulk file is missing now. Returns the record; raises TooLong once it has been
    missing for more than the grace period."""
    now: datetime = datetime.now(UTC) if at is None else at
    since = str((current(data_dir) or {}).get("since") or now.isoformat(timespec="seconds"))
    grace = grace_days()
    record: dict[str, Any] = {
        "since": since,
        "last_checked": now.isoformat(timespec="seconds"),
        "error": error,
        "grace_days": grace,
    }
    path = record_file(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=1) + "\n")
    days = (now - datetime.fromisoformat(since)).total_seconds() / 86400
    if days > grace:
        raise TooLong(
            f"the CFPB bulk file has been unavailable since {since[:10]}, more than"
            f" {grace} days ({error}); see docs/operations.md,"
            " 'When the CFPB bulk file is missing'"
        )
    return record


def clear(data_dir: Path) -> None:
    """The bulk file answered: the outage, if any, is over."""
    record_file(data_dir).unlink(missing_ok=True)
