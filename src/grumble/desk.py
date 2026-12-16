"""The approval desk: drafts by a model that wait for a person's decision (#129).

Reviews and summaries are published once their checks pass. A draft that would lead to an action
(open an issue, set a target, change code) waits here instead. Each draft is one file beside the
evidence it came from. A person approves it, fixes it, or sends it back with a reason
(`grumble desk` opens the page, desk_server.py), and each decision is added to a log that is
never rewritten.

A decision belongs to the exact text it was made on, by its hash. When the text changes, the draft
waits again. Code that acts on a draft must ask `approved()` for the text to use.

The site gets totals only, with two exceptions. An incident draft is already public: once a person
has checked it, the status page says so, shows their wording, or drops it. A made-up example of a
kind of complaint (patterns.py) is published once a person approves it, and never before.
"""

import hashlib
import json
import re
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

KINDS = {
    "incident": "Incident drafts",
    "prd": "Product requirement drafts",
    "issue": "Draft issues",
    "change": "Proposed code changes",
    "example": "Made-up examples",
}
APPROVED, CHANGED, SENT_BACK = "approved", "changed", "sent back"
WAITING = "waiting"
FILE = "desk.json"

# one thing a draft was written from: a line of text, or {"source", "url", "text"} when the source
# is a public page of this project. Only our own code makes the address, never a model.
type Evidence = str | dict[str, str]


def folder(data_dir: Path) -> Path:
    return data_dir / "desk"


def sha(title: str, text: str) -> str:
    return hashlib.sha256(json.dumps([title, text]).encode()).hexdigest()


def _path(data_dir: Path, draft_id: str) -> Path:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", draft_id):
        raise ValueError(f"not a draft id: {draft_id!r}")
    return folder(data_dir) / "drafts" / f"{draft_id}.json"


def _write(path: Path, draft: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    partial.write_text(json.dumps(draft, indent=1, ensure_ascii=False) + "\n")
    partial.replace(path)


def add(
    data_dir: Path,
    kind: str,
    draft_id: str,
    title: str,
    text: str,
    evidence: Sequence[Evidence],
    model: str,
    now: datetime,
) -> bool:
    """Put a draft on the desk. Adding the same draft again changes nothing, even after a person
    has fixed its text. A draft the model has rewritten replaces the old one and waits again.
    Returns whether the desk changed."""
    if kind not in KINDS:
        raise ValueError(f"unknown kind of draft: {kind}")
    path = _path(data_dir, draft_id)
    drafted = sha(title, text)
    if path.exists() and json.loads(path.read_text())["drafted_sha"] == drafted:
        return False
    _write(
        path,
        {
            "id": draft_id,
            "kind": kind,
            "title": title,
            "text": text,
            "evidence": list(evidence),
            "model": model,
            "drafted_at": now.isoformat(timespec="seconds"),
            "drafted_sha": drafted,
        },
    )
    return True


def decisions(data_dir: Path) -> list[dict[str, Any]]:
    log = folder(data_dir) / "decisions.jsonl"
    return [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []


def drafts(data_dir: Path) -> list[dict[str, Any]]:
    """Every draft with its `state` and the decision that stands, oldest first."""
    by_text = {(d["id"], d["sha"]): d for d in decisions(data_dir)}  # the latest one wins
    found = []
    for path in (folder(data_dir) / "drafts").glob("*.json"):
        draft = json.loads(path.read_text())
        stands = by_text.get((draft["id"], sha(draft["title"], draft["text"])))
        state = stands["decision"] if stands else WAITING
        if state == APPROVED and stands and stands["sha"] != draft["drafted_sha"]:
            state = CHANGED  # approving a person's own wording again doesn't make it the model's
        found.append({**draft, "state": state, "decision": stands})
    return sorted(found, key=lambda d: (d["drafted_at"], d["id"]))


def waiting(data_dir: Path) -> list[dict[str, Any]]:
    return [d for d in drafts(data_dir) if d["state"] == WAITING]


def approved(data_dir: Path, draft_id: str) -> dict[str, Any] | None:
    """The draft as a person approved it, or None. Ask this right before acting on a draft."""
    return next(
        (d for d in drafts(data_dir) if d["id"] == draft_id and d["state"] in (APPROVED, CHANGED)),
        None,
    )


def decide(
    data_dir: Path,
    draft_id: str,
    seen: str,
    decision: str,
    now: datetime,
    reason: str = "",
    title: str | None = None,
    text: str | None = None,
    wrong: bool = False,
) -> None:
    """Record a person's decision on the text they saw (`seen` is its hash).

    CHANGED saves their wording and approves it. A fix and a draft sent back need a reason.
    `wrong` marks a draft sent back because it was mistaken, not just unwanted."""
    path = _path(data_dir, draft_id)
    draft = json.loads(path.read_text())
    if sha(draft["title"], draft["text"]) != seen:
        raise ValueError("The draft changed after you opened it. Read the new text first.")
    reason = reason.strip()
    if decision not in (APPROVED, CHANGED, SENT_BACK):
        raise ValueError(f"unknown decision: {decision}")
    if decision != APPROVED and not reason:
        raise ValueError("Give a reason, so the next draft can be better.")
    record: dict[str, Any] = {
        "id": draft_id,
        "kind": draft["kind"],
        "decision": decision,
        "reason": reason,
    }
    if decision == SENT_BACK:
        record["wrong"] = wrong
    if decision == CHANGED:
        new = {"title": (title or "").strip(), "text": text or ""}
        if draft["kind"] == "change" and not new["text"].endswith("\n"):
            new["text"] += "\n"  # a diff without its last line break can't be applied
        if not all(v.strip() for v in new.values()):
            raise ValueError("A fixed draft needs a title and a text.")
        if sha(**new) == seen:
            raise ValueError("Nothing was changed. Approve the draft instead.")
        record["before"] = {"title": draft["title"], "text": draft["text"]}
        draft.update(new)
    record |= {
        "sha": sha(draft["title"], draft["text"]),
        "decided_at": now.isoformat(timespec="seconds"),
    }
    # the decision first: if the second write fails, the draft is still waiting, never approved
    log = folder(data_dir) / "decisions.jsonl"
    with log.open("a") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    if decision == CHANGED:
        _write(path, draft)


def incident_id(incident_file: Path) -> str:
    """A draft id for a run's incident file: its name in the characters an id may have."""
    stem = incident_file.name.removesuffix(".incident.json")
    return "incident-" + re.sub(r"[^a-z0-9_-]", "-", stem.lower())


def add_incidents(data_dir: Path) -> int:
    """Put every incident draft (#77) on the desk. Returns how many are new."""
    added = 0
    for path in sorted((data_dir / "runs").glob("*.incident.json")):
        found = json.loads(path.read_text())
        parts = [found["cause_text"] or "The model gave no explanation."]
        parts += [f"- {c['text']}" for c in found["claims"]]
        if found["checks"]:
            parts += ["", "To check next:", *(f"- {c}" for c in found["checks"])]
        evidence = [e for c in found["claims"] for e in c["evidence"]]
        lines = {e["id"]: e["text"] for e in [*found["cause_evidence"], *evidence]}
        added += add(
            data_dir,
            "incident",
            incident_id(path),
            f"Likely cause: {found['cause']}",
            "\n".join(parts),
            [f"[{i}] {text}" for i, text in lines.items()],
            found["model"],
            datetime.fromisoformat(found["drafted_at"]),
        )
    return added


def totals(data_dir: Path) -> list[dict[str, Any]]:
    """How many drafts of each kind wait or were decided on. No titles, texts or reasons."""
    all_drafts = drafts(data_dir)

    def count(kind: str, state: str) -> int:
        return sum(d["kind"] == kind and d["state"] == state for d in all_drafts)

    return [
        {
            "kind": kind,
            "label": label,
            "waiting": count(kind, WAITING),
            "approved": count(kind, APPROVED),
            "changed": count(kind, CHANGED),
            "sent_back": count(kind, SENT_BACK),
        }
        for kind, label in KINDS.items()
    ]


def publish(data_dir: Path, out_dir: Path) -> Path:
    target = out_dir / FILE
    from grumble import feedback

    totals_now = {"kinds": totals(data_dir), "ai_reviewers": feedback.ai_totals(data_dir)}
    target.write_text(json.dumps(totals_now, indent=1) + "\n")
    return target
