"""Match the parties named in enforcement actions to company names in the complaint data.

An action's title names one or more parties ("TransUnion Rental Screening Solutions, Inc. and
Trans Union LLC", "Flurish, Inc., d/b/a LendUp"), sometimes people as well. Each company party is
reduced to a key (lower case, no punctuation, no legal suffix such as Inc. or N.A.) and compared
with the keys of the complaint companies:

- the same key: an exact match, accepted;
- a close key: a candidate, which a person checks before it goes into the reviewed match table
  (transform/seeds/enforcement_company_matches.csv). A candidate is never used unreviewed.

People named in an action are never matched: complaint companies are companies.
"""

import csv
import re
from dataclasses import dataclass, fields
from difflib import SequenceMatcher
from pathlib import Path
from typing import Literal

_YEAR = re.compile(r"\s*\((?:\d{4}|[^)]*\d{4}[^)]*)\)\s*$")
_ET_AL = re.compile(r",?\s*et\s+al\.?", re.IGNORECASE)
_ALIAS = re.compile(r",?\s*\b(?:d/b/a|dba|f/k/a|fka|a/k/a|aka)\b\.?\s+", re.IGNORECASE)
_LIST = re.compile(r"\s*,\s*(?:and\s+)?|\s+and\s+", re.IGNORECASE)
_SUFFIX_PIECE = re.compile(
    r"^(?:inc|llc|l\.l\.c|n\.a|ltd|corp|co|l\.p\.a|lpa|lp|l\.p|llp|p\.c|pc|plc|fsb|pllc)\.?$",
    re.IGNORECASE,
)
# Trailing words that say what kind of legal entity it is, not who it is (longest first).
_SUFFIXES = [
    ["national", "association"],
    ["l", "l", "c"],
    ["l", "p", "a"],
    ["n", "a"],
    ["l", "p"],
    ["p", "c"],
]
_SUFFIX_WORDS = {
    "inc", "incorporated", "llc", "corp", "corporation", "co", "company", "ltd", "limited", "lp",
    "llp", "lpa", "pa", "pc", "plc", "fsb", "pllc", "na",
}  # fmt: skip
# Words that show a name is a business, not a person.
_BUSINESS_WORDS = {
    "bank", "bancorp", "financial", "finance", "mortgage", "services", "service", "servicing",
    "credit", "group", "capital", "lending", "lender", "loan", "loans", "holdings", "holding",
    "management", "solutions", "funding", "title", "union", "trust", "card", "cards", "collection",
    "collections", "recovery", "law", "firm", "associates", "partners", "america", "american",
    "national", "first", "payments", "payment", "insurance", "auto", "home", "homes", "systems",
    "acceptance", "investments", "realty", "savings", "federal", "consumer", "debt", "legal",
    "enterprises", "international", "technologies", "pawn", "cash", "money", "check", "student",
    "education", "college", "university", "academy", "advance", "advisors", "global", "media",
}  # fmt: skip

Method = Literal["exact", "candidate"]
CANDIDATE_RATIO = 0.85  # how alike two keys must be (0 to 1) to be listed for review
MAX_CANDIDATES = 3


@dataclass(frozen=True)
class Proposal:
    action_id: str
    party: str
    company: str
    method: Method
    score: float


def parties(title: str) -> list[str]:
    """The companies and people an action's title names, in order."""
    title = _ET_AL.sub("", _YEAR.sub("", title.strip())).strip().rstrip(",;")
    out: list[str] = []
    for part in title.split(";"):
        for name in _ALIAS.split(part):
            pieces = [p.strip().rstrip(",") for p in _LIST.split(name.strip()) if p.strip()]
            pieces = [p[4:] if p.lower().startswith("and ") else p for p in pieces]
            merged: list[str] = []
            for piece in pieces:
                if merged and _SUFFIX_PIECE.match(piece):
                    merged[-1] = f"{merged[-1]}, {piece}"
                else:
                    merged.append(piece)
            out += [m for m in merged if m]
    return out


def key(name: str) -> str:
    """A company name reduced to what identifies it: lower case, no punctuation, no legal suffix."""
    words = [w for w in re.sub(r"[^a-z0-9]+", " ", name.lower()).split() if w != "and"]
    if words[:1] == ["the"]:
        words = words[1:]
    changed = True
    while changed and len(words) > 1:
        changed = False
        for suffix in _SUFFIXES:
            if len(words) > len(suffix) and words[-len(suffix) :] == suffix:
                words = words[: -len(suffix)]
                changed = True
        if len(words) > 1 and words[-1] in _SUFFIX_WORDS:
            words = words[:-1]
            changed = True
    return " ".join(words)


def looks_like_person(name: str) -> bool:
    """Two to four capitalised words or initials, none of them a business or legal-entity word."""
    words = name.replace(",", " ").split()
    if not 2 <= len(words) <= 4:
        return False
    lowered = {re.sub(r"[^a-z]", "", w.lower()) for w in words}
    if lowered & (_BUSINESS_WORDS | _SUFFIX_WORDS):
        return False
    return all(re.fullmatch(r"[A-Z][a-z'\u2019-]+|[A-Z]\.?|(?:Jr|Sr|II|III)\.?", w) for w in words)


def propose(actions: dict[str, str], companies: list[str]) -> list[Proposal]:
    """Exact matches and candidates for review, for every company party of every action."""
    by_key: dict[str, list[str]] = {}
    for company in companies:
        by_key.setdefault(key(company), []).append(company)
    # compare spaceless keys, grouped by their first three letters to keep it quick
    squashed = {k: k.replace(" ", "") for k in by_key}
    by_start: dict[str, list[str]] = {}
    for k, s in squashed.items():
        by_start.setdefault(s[:3], []).append(k)

    out: list[Proposal] = []
    for action_id, title in actions.items():
        for party in parties(title):
            if looks_like_person(party):
                continue
            k = key(party)
            if k in by_key:
                out += [Proposal(action_id, party, c, "exact", 1.0) for c in by_key[k]]
                continue
            s = k.replace(" ", "")
            scored = []
            for other in by_start.get(s[:3], []):
                o = squashed[other]
                ratio = SequenceMatcher(None, s, o).ratio()
                prefix = min(len(s), len(o)) >= 6 and (o.startswith(s) or s.startswith(o))
                if ratio >= CANDIDATE_RATIO or prefix:
                    scored.append((round(ratio, 3), other))
            for ratio, other in sorted(scored, reverse=True)[:MAX_CANDIDATES]:
                out += [Proposal(action_id, party, c, "candidate", ratio) for c in by_key[other]]
    return out


# --- the reviewed match table -------------------------------------------------------------------

Decision = Literal["accept", "reject", ""]
SAME_NAME = "same name after removing case, punctuation and legal suffixes"


@dataclass(frozen=True)
class Row:
    """One line of the reviewed match table: a party, a complaint company, and the decision."""

    action_id: str
    party: str
    company_name: str
    method: Method
    decision: Decision  # "" = a candidate no one has reviewed yet
    note: str


def update(reviewed: list[Row], proposals: list[Proposal]) -> list[Row]:
    """The match table after a new run: earlier decisions kept, new exact matches accepted, new
    candidates added with no decision for a person to fill in."""
    rows = {(r.action_id, r.party, r.company_name): r for r in reviewed}
    for p in proposals:
        if (p.action_id, p.party, p.company) in rows:
            continue
        decision: Decision = "accept" if p.method == "exact" else ""
        note = SAME_NAME if p.method == "exact" else ""
        rows[(p.action_id, p.party, p.company)] = Row(
            p.action_id, p.party, p.company, p.method, decision, note
        )
    return sorted(rows.values(), key=lambda r: (r.action_id, r.party, r.company_name))


def read_rows(path: Path) -> list[Row]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return [_row(line, n) for n, line in enumerate(csv.DictReader(f), start=2)]


def _row(line: dict[str, str], n: int) -> Row:
    """A CSV line as a Row; a method or decision the table does not allow is an error."""
    method, decision = line["method"], line["decision"]
    if method not in ("exact", "candidate"):
        raise ValueError(f"line {n}: method must be exact or candidate, not {method!r}")
    if decision not in ("accept", "reject", ""):
        raise ValueError(f"line {n}: decision must be accept, reject or empty, not {decision!r}")
    return Row(
        line["action_id"], line["party"], line["company_name"], method, decision, line["note"]
    )


def write_rows(path: Path, rows: list[Row]) -> None:
    with path.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow([f.name for f in fields(Row)])
        writer.writerows([[getattr(r, f.name) for f in fields(Row)] for r in rows])
