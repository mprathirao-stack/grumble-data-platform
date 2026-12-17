"""CFPB enforcement actions: read the public index and each action's page into validated records.

The CFPB lists every public enforcement action at consumerfinance.gov/enforcement/actions/
(robots.txt allows it). Each action's page has structured details (forum, court, docket number,
filing date, status, products, documents) and a few paragraphs of text that state the money
ordered. This module fetches the pages politely, keeps them as-is, parses them into `Action`
records, and loads the newest copy into the warehouse as nested documents (lists of products,
documents and amounts).

Pages change rarely, so a copy is fetched about once a week.
"""

import gzip
import json
import re
import time
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Literal

import duckdb
import httpx
from bs4 import BeautifulSoup, Tag
from pydantic import BaseModel

from grumble.ingest.bulk import USER_AGENT

SITE = "https://www.consumerfinance.gov"
INDEX = "/enforcement/actions/"
# A copy listing fewer than this share of the last copy's actions is treated as a broken fetch.
MIN_SHARE_OF_LAST = 0.9

Kind = Literal["civil_penalty", "redress", "disgorgement", "other"]


class Amount(BaseModel):
    """A dollar amount in an action's text, what it is for, and the sentence it came from."""

    kind: Kind
    usd: int
    # ordered but suspended (usually for inability to pay), so not counted as money paid
    suspended: bool = False
    sentence: str


class Document(BaseModel):
    title: str
    url: str


class Action(BaseModel):
    slug: str
    url: str
    company: str
    filed_on: date | None
    forum: str | None
    court: str | None
    docket_number: str | None
    status: str | None
    products: list[str]
    documents: list[Document]
    summary: str
    amounts: list[Amount]
    fetched_at: datetime

    def total(self, kind: Kind) -> int:
        """Money of one kind ordered and not suspended; each distinct amount counts once."""
        return sum(a.usd for a in self.amounts if a.kind == kind and not a.suspended)


# --- parsing ------------------------------------------------------------------------------------


def parse_index(html: str) -> tuple[list[str], bool]:
    """The action slugs on one index page, and whether there is a next page."""
    soup = BeautifulSoup(html, "html.parser")
    slugs = []
    for article in soup.select("article"):
        link = article.select_one(f"a[href^='{INDEX}']")
        if link is not None:
            slugs.append(str(link["href"]).removeprefix(INDEX).strip("/"))
    more = soup.select_one("a.m-pagination__btn-next[href]") is not None
    return slugs, more


def parse_action(html: str, slug: str, fetched_at: datetime) -> Action:
    soup = BeautifulSoup(html, "html.parser")
    details = soup.select_one(".m-related-metadata")
    if details is None:
        raise ValueError(f"{slug}: no action details on the page")
    fields = {
        heading.get_text(strip=True): heading.parent
        for heading in details.select(".m-related-metadata__item-container > h3")
        if heading.parent is not None
    }

    def value(name: str) -> str | None:
        box = fields.get(name)
        if box is None:
            return None
        items = [li.get_text(" ", strip=True) for li in box.select("li")]
        if items:  # a list, e.g. an action brought in two forums
            return "; ".join(i for i in items if i) or None
        parts = [t.strip() for t in box.find_all(string=True, recursive=True)]
        parts = [t for t in parts if t and t not in (name, "See status definitions")]
        return " ".join(parts) or None

    filed = fields.get("Initial filing date")
    stamp = filed.select_one("time[datetime]") if filed else None
    products_box = fields.get("Products")
    body = soup.select_one(".m-full-width-text")
    paragraphs = [p for p in body.select("p")] if body else []
    # body text only: a paragraph that is nothing but a link is a document or press release title
    text = [p.get_text(" ", strip=True) for p in paragraphs if not _only_links(p)]
    links = body.select("a[href$='.pdf']") if body else []
    title = soup.select_one("h1")
    return Action(
        slug=slug,
        url=f"{SITE}{INDEX}{slug}/",
        company=title.get_text(" ", strip=True) if title else slug,
        filed_on=datetime.fromisoformat(str(stamp["datetime"])).date() if stamp else None,
        forum=value("Forum"),
        court=value("Court"),
        docket_number=value("Docket number"),
        status=value("Status"),
        products=[s.get_text(strip=True) for s in products_box.select(".a-tag-topic__text")]
        if products_box
        else [],
        documents=[Document(title=a.get_text(" ", strip=True), url=str(a["href"])) for a in links],
        summary="\n\n".join(t for t in text if t),
        amounts=_distinct(find_amounts(" ".join(text))),
        fetched_at=fetched_at,
    )


def _only_links(p: Tag) -> bool:
    own = p.get_text("", strip=True)
    linked = "".join(a.get_text("", strip=True) for a in p.select("a"))
    return bool(own) and own == linked


def _distinct(amounts: list[Amount]) -> list[Amount]:
    seen: set[tuple[str, int]] = set()
    out = []
    for a in amounts:
        if (a.kind, a.usd) not in seen:
            seen.add((a.kind, a.usd))
            out.append(a)
    return out


# --- amounts -----------------------------------------------------------------------------------

# Ends on a digit, so the comma after an amount stays in the sentence. One page has a stray space
# inside a number ("$111,135, 620 in civil money penalties"), which is read as one number.
_MONEY = re.compile(
    r"\$\s?(\d(?:[\d,]*\d)?(?:, \d{3}(?= in civil))?(?:\.\d+)?)(?:\s+(million|billion|trillion))?",
    re.IGNORECASE,
)
_SCALE = {None: 1, "million": 10**6, "billion": 10**9, "trillion": 10**12}
# Checked in this order: "disgorgement" and "penalty" are more specific than money paid back.
_KINDS: list[tuple[Kind, re.Pattern[str]]] = [
    ("disgorgement", re.compile(r"disgorg", re.IGNORECASE)),
    ("civil_penalty", re.compile(r"penalt|\bfine\b", re.IGNORECASE)),
    (
        "redress",
        re.compile(
            r"redress|restitution|refund|reimburs|compensat|(?<!injunctive )relief", re.IGNORECASE
        ),
    ),
]
# A sentence ends at . ! or ? before a capital, but not after an initial like "U.S." or "N.A.".
_SENTENCE_END = re.compile(r"(?<![A-Z]\.)(?<=[.!?])\s+(?=[A-Z\"“])")
_CLAUSE_BREAK = re.compile(r",|;|\band\b|\$")
# "penalties of $64,235 and $100,000": an amount right after another takes the same kind
_JUST_A_LIST = re.compile(r"^\s*(?:,|and|or|,\s*and)\s*$")
# "a suspended judgment of $3 million": said before its amount, it is about the next one
_SUSPENDED_NEXT = re.compile(r"\b(?:an?|the)\s+suspended\s+\w+", re.IGNORECASE)
WINDOW = 60  # characters on each side of an amount that can say what it is for


def find_amounts(text: str) -> list[Amount]:
    """Every dollar amount in the text, classified by the words right after it, else right before.

    "$3 million in consumer redress" and "a civil money penalty of $2 million" both work. An amount
    with no telling word near it ("$1.8 trillion in assets", "invest $2 million") is "other".
    """
    found: list[Amount] = []
    for sentence in _SENTENCE_END.split(text):
        matches = list(_MONEY.finditer(sentence))
        for i, m in enumerate(matches):
            scale = _SCALE[m.group(2).lower() if m.group(2) else None]
            usd = round(float(re.sub(r"[, ]", "", m.group(1))) * scale)
            after = _CLAUSE_BREAK.split(sentence[m.end() : m.end() + WINDOW])[0]
            before = _CLAUSE_BREAK.split(sentence[max(0, m.start() - WINDOW) : m.start()])[-1]
            kind = _kind(after) or _kind(before)
            if (
                kind is None
                and i
                and _JUST_A_LIST.match(sentence[matches[i - 1].end() : m.start()])
            ):
                kind = found[-1].kind
            # "suspended" anywhere before the next amount, unless it describes that next one
            since = matches[i - 1].end() if i else 0
            upto = matches[i + 1].start() if i + 1 < len(matches) else len(sentence)
            following = sentence[m.end() : upto]
            if i + 1 < len(matches):
                following = _SUSPENDED_NEXT.sub("", following)
            suspended = "suspend" in following.lower() or bool(
                _SUSPENDED_NEXT.search(sentence[since : m.start()])
            )
            found.append(
                Amount(
                    kind=kind or "other", usd=usd, suspended=suspended, sentence=sentence.strip()
                )
            )
    return found


def _kind(words: str) -> Kind | None:
    for kind, pattern in _KINDS:
        if pattern.search(words):
            return kind
    return None


# --- fetching ----------------------------------------------------------------------------------


@dataclass
class Fetched:
    folder: Path
    listed: int
    parsed: int
    missing: list[str] = field(default_factory=list)


def client() -> httpx.Client:
    return httpx.Client(
        base_url=SITE, headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=60
    )


def copies(bronze_dir: Path) -> list[Path]:
    """The fetched copies, oldest first (one folder per day, named YYYY-MM-DD)."""
    return sorted(p.parent for p in bronze_dir.glob("*/actions.jsonl"))


def fetch(
    bronze_dir: Path,
    http: httpx.Client,
    *,
    now: datetime | None = None,
    every_days: int = 0,
    pause: float = 1.5,
) -> Fetched | None:
    """Fetch the index and every action page into bronze_dir/<today>/; None if the last is recent.

    One request every `pause` seconds. Pages are kept gzipped next to the parsed actions.jsonl, so a
    parser fix can be re-run on them without fetching again. An action listed in the index whose
    page cannot be read is recorded in missing.txt rather than failing the copy.
    """
    now = now or datetime.now(UTC)
    previous = copies(bronze_dir)
    if previous and every_days:
        last = date.fromisoformat(previous[-1].name)
        if (now.date() - last).days < every_days:
            return None

    slugs: list[str] = []
    page = 1
    while True:
        response = http.get(INDEX, params={"page": page} if page > 1 else None)
        response.raise_for_status()
        found, more = parse_index(response.text)
        slugs += [s for s in found if s not in slugs]
        time.sleep(pause)
        if not more:
            break
        page += 1

    if previous:
        before = sum(1 for _ in (previous[-1] / "actions.jsonl").open())
        if len(slugs) < MIN_SHARE_OF_LAST * before:
            raise RuntimeError(
                f"the index listed {len(slugs)} actions, the last copy had {before}: "
                "not saving a copy that may be incomplete"
            )

    folder = bronze_dir / now.date().isoformat()
    pages = folder / "pages"
    pages.mkdir(parents=True, exist_ok=True)
    actions, missing = [], []
    for slug in slugs:
        response = http.get(f"{INDEX}{slug}/")
        time.sleep(pause)
        if response.status_code == 404:
            missing.append(slug)
            continue
        response.raise_for_status()
        (pages / f"{slug}.html.gz").write_bytes(gzip.compress(response.content))
        try:
            actions.append(parse_action(response.text, slug, now))
        except ValueError:
            missing.append(slug)
    lines = "".join(a.model_dump_json() + "\n" for a in actions)
    (folder / "actions.jsonl").write_text(lines)
    (folder / "missing.txt").write_text("".join(f"{s}\n" for s in missing))
    return Fetched(folder=folder, listed=len(slugs), parsed=len(actions), missing=missing)


def reparse(folder: Path) -> int:
    """Parse a copy's saved pages again (after a parser fix) without fetching; return the count."""
    fetched_at = read(folder)[0].fetched_at if (folder / "actions.jsonl").stat().st_size else None
    when = fetched_at or datetime.fromisoformat(folder.name).replace(tzinfo=UTC)
    actions = [
        parse_action(
            gzip.decompress(path.read_bytes()).decode(), path.name.removesuffix(".html.gz"), when
        )
        for path in sorted((folder / "pages").glob("*.html.gz"))
    ]
    (folder / "actions.jsonl").write_text("".join(a.model_dump_json() + "\n" for a in actions))
    return len(actions)


# --- loading -----------------------------------------------------------------------------------


def load(bronze_dir: Path, warehouse: Path) -> int:
    """Replace bronze_enforcement.actions in the warehouse with the newest copy; return its rows."""
    found = copies(bronze_dir)
    if not found:
        raise FileNotFoundError(f"no enforcement copy in {bronze_dir}; run `grumble enforcement`")
    newest = found[-1] / "actions.jsonl"
    with duckdb.connect(str(warehouse)) as con:
        con.execute("create schema if not exists bronze_enforcement")
        con.execute(
            "create or replace table bronze_enforcement.actions as "
            "select *, ? as _copy_date from read_json(?, format = 'newline_delimited', "
            "columns = ?)",
            [found[-1].name, str(newest), _COLUMNS],
        )
        [(rows,)] = con.execute("select count(*) from bronze_enforcement.actions").fetchall()
    return int(rows)


# Explicit types, so an empty copy or a missing field still loads with the same shape.
_COLUMNS = {
    "slug": "varchar",
    "url": "varchar",
    "company": "varchar",
    "filed_on": "date",
    "forum": "varchar",
    "court": "varchar",
    "docket_number": "varchar",
    "status": "varchar",
    "products": "varchar[]",
    "documents": "struct(title varchar, url varchar)[]",
    "summary": "varchar",
    "amounts": "struct(kind varchar, usd bigint, suspended boolean, sentence varchar)[]",
    "fetched_at": "timestamptz",
}


def read(folder: Path) -> list[Action]:
    """The parsed actions of one copy."""
    return [Action.model_validate(json.loads(line)) for line in (folder / "actions.jsonl").open()]
