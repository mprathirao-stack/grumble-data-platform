"""The morning brief: what needs attention after the daily run, and nothing else (#130).

A short private list, worked out by code: a failed run, old data, a missing source file, a live
site that is behind, a weekly review held back, complaint counts outside their forecast, and drafts
waiting on the approval desk. On a quiet day it says nothing needs attention. It is kept in the
data folder, printed by `grumble brief` and shown at the top of the approval desk.

The volume check uses forecasts as they were made. Each run's forecast is saved before the days it
covers are complete, and those days are compared with it three weeks later. The range holds about
8 days in 10 by design, so one day outside it means nothing: 4 of the last 7 is the limit.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from grumble import desk, ops
from grumble.ingest import outage

DAYS = 7  # newest complete days compared with their forecasts
LIMIT = 4  # of DAYS outside the range before it is worth a look


def folder(data_dir: Path) -> Path:
    return data_dir / "brief"


def save_forecast(data_dir: Path, forecast: dict[str, Any] | None) -> None:
    """Keep the ranges a run published, under the last complete day they were made from. The first
    one made from a day stays: a later one might already know more."""
    if forecast is None:
        return
    path = folder(data_dir) / "forecasts" / f"{forecast['complete_through']}.json"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(forecast["forecast"]) + "\n")


def outside(data_dir: Path, forecast: dict[str, Any]) -> list[str] | None:
    """The newest complete days whose count fell outside the range forecast for them, or None while
    too few forecasts are saved. Each day uses the newest forecast made before it."""
    saved = sorted((folder(data_dir) / "forecasts").glob("????-??-??.json"))
    days = [d for d in forecast["recent"] if d["complete"]][-DAYS:]
    found = []
    for day in days:
        before = [p for p in saved if p.stem < day["date"]]
        ranges = {r["date"]: r for r in json.loads(before[-1].read_text())} if before else {}
        if day["date"] not in ranges:
            return None
        expected = ranges[day["date"]]
        if not expected["low"] <= day["complaints"] <= expected["high"]:
            found.append(day["date"])
    return found if len(days) == DAYS else None


def live_site(url: str) -> dict[str, Any] | None:
    """The status file the live site serves, or None when it can't be read."""
    try:
        reply = httpx.get(f"{url.rstrip('/')}/data/status.json", timeout=30, follow_redirects=True)
        return reply.raise_for_status().json()
    except httpx.HTTPError, ValueError:
        return None


def build(
    data_dir: Path, site_data: Path, now: datetime, site: str | None = None
) -> dict[str, Any]:
    """The items that need attention, most urgent first, and notes on what couldn't be checked."""
    items, notes = [], []

    def item(text: str, look: str) -> None:
        items.append({"text": text, "look": look})

    history = ops._history(data_dir)
    last = history[-1] if history else None
    if last and last["status"] == "failed":
        item(f"The last run failed at the {last['failed_step']} step.", "The status page")
    elif last:
        # the steps after the data is published: they fail the run, but not its data
        latest = {line["step"]: line for line in ops.read_run(data_dir, last["run_id"])}
        if failed := [s for s, line in latest.items() if not line["ok"] and s != "brief"]:
            item(
                f"The data was published, but a later step failed: {', '.join(failed)}.", "Airflow"
            )
    fresh = ops.objectives(history, now)["freshness"]
    if not fresh["met"]:
        age = fresh["hours_since"]
        item(
            "No run has succeeded yet."
            if age is None
            else f"The data is {age:.0f} hours old; the limit is {fresh['target_hours']}.",
            "The status page",
        )
    if site:
        live = live_site(site)
        local = site_data / "status.json"
        made_here = json.loads(local.read_text())["generated_at"] if local.exists() else ""
        if live is None:
            item("The live site's status file couldn't be read.", site)
        elif live["generated_at"] < made_here:
            item("The live site is behind: the last deploy didn't reach it.", "The deploy log")
    if missing := outage.current(data_dir):
        item(
            f"The CFPB's bulk file has been missing since {missing['since'][:10]}. Runs fail after "
            f"{missing['grace_days']} days.",
            "docs/operations.md",
        )

    site_json = site_data / "site.json"
    forecast = json.loads(site_json.read_text()).get("forecast") if site_json.exists() else None
    if forecast is None:
        notes.append("Complaint counts weren't checked: there is no forecast.")
    else:
        save_forecast(data_dir, forecast)
        days = outside(data_dir, forecast)
        if days is None:
            notes.append("Complaint counts weren't checked: too few forecasts are saved yet.")
        elif len(days) >= LIMIT:
            item(
                f"{len(days)} of the last {DAYS} complete days were outside their forecast range: "
                f"{', '.join(days)}.",
                "The forecast on the site",
            )

    reviews = sorted((data_dir / "reviews").glob("????-??-??.json"))
    newest = json.loads(reviews[-1].read_text()) if reviews else None
    if newest and newest["status"] == "held":
        item(f"The review of the week of {newest['week_start']} was held back.", "/reviews")

    if count := len(desk.waiting(data_dir)):
        item(f"{drafts_waiting(count)} on the approval desk.", "grumble desk")
    return {"made_at": now.isoformat(timespec="seconds"), "items": items, "notes": notes}


def drafts_waiting(count: int) -> str:
    return "1 draft is waiting" if count == 1 else f"{count} drafts are waiting"


def save(data_dir: Path, brief: dict[str, Any]) -> None:
    folder(data_dir).mkdir(parents=True, exist_ok=True)
    (folder(data_dir) / "latest.json").write_text(json.dumps(brief, indent=1) + "\n")


def text(data_dir: Path, now: datetime) -> str:
    """The saved brief as plain text, with a warning when it is from an earlier day's run."""
    path = folder(data_dir) / "latest.json"
    if not path.exists():
        return "There is no morning brief yet. The daily run writes it."
    brief = json.loads(path.read_text())
    made = datetime.fromisoformat(brief["made_at"])
    lines = [f"Morning brief, {made:%Y-%m-%d %H:%M} UTC"]
    if (old := now - made) > timedelta(hours=ops.FRESHNESS_HOURS):
        lines.append(f"This brief is {old.total_seconds() / 3600:.0f} hours old: no run since.")
    lines += [f"- {i['text']} See: {i['look']}." for i in brief["items"]]
    if not brief["items"]:
        lines.append("Nothing needs attention.")
    return "\n".join([*lines, *brief["notes"]])
